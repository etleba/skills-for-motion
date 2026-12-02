# Adaptive Dark and Light Arrangements

> **Load when:** designing light and dark (or other) themes, animating a switch between them, building surface depth and elevation, adapting type and symbols to reversed polarity, or checking how hosts, clients and user settings transform the delivered colours.

## Design each polarity on its own terms

Inverting a light design does not make a dark one: emphasis reverses, shadows stop working, saturated colours glow, and thin light strokes spread.

1. Write the semantic hierarchy once: primary and secondary text, accent, warning and error, selected and focused states, surface levels, data series. This hierarchy is what both themes must keep.
2. For each polarity choose, separately: foreground tones for each text role, background layers for each surface level, accent strength, and the depth cue that separates levels.
3. Dark arrangements: avoid pure black for large surfaces when panels smear dark detail or when light text halates on it; separate levels by surface lightness rather than shadow; reconsider accent strength. Sources disagree on whether dark-mode accents need more or less saturation, because the failures differ: a saturated accent can glow and dominate on dark (the Helmholtz-Kohlrausch effect, `references/colour-system-and-working-space.md`), while a desaturated one can lose its identity. Diagnose which failure you see and correct that, rather than applying either rule.
4. Build each theme's palette from its uses (`references/gamut-palettes-and-roles.md`), bind colours to roles, and resolve every role per theme.
5. Compare the two themes with real content, real data and every state, then compare them through the transition.

## Build depth and elevation that survive both themes

| Cue | Works well | Watch |
|---|---|---|
| surface tone (higher surfaces lighter, or tinted) | dark themes, where shadows are weak | every level needs a distinct but quiet step |
| key and ambient shadow | light themes | the same shadow can vanish on a dark panel or look heavy on a light one; compensate per surface lightness |
| inset, bevel, outline | dense interfaces, forced colours | can look dated or busy; keep strokes consistent |
| translucent material over content | layered motion | contrast changes with the backdrop; needs an opaque alternative |

Pair cues deliberately and keep their meanings separate: shadow distance, tint opacity and surface tone should all say "higher" the same way. Test with surfaces and backgrounds that change and with overlapping states (a menu over a dialog over a page).

For elevation driven by a number, `scripts/palette_builder.py` (`mode: elevation`) computes surfaces with the model the target uses:

- **Material 2 overlay:** white at alpha (4.5 ln(dp + 1) + 2)% composited over the dark surface;
- **Flutter Material 3 tint table:** 0, 1, 3, 6, 8 and 12 dp map to 0, 5, 8, 11, 12 and 14% of the tint colour, interpolated between and clamped above;
- **discrete surface roles:** later Material versions replace elevation tint with named surface container roles; give those colours directly, read from the host's generated scheme, and check each surface's text and icon pairs per mode as for any role.

These models are not interchangeable; find which one the target framework and version use, then check text contrast on every resulting surface (`min_text_contrast`). A continuously lifting surface (a card picked up and dragged) should animate one cue consistently rather than mixing tint and shadow changes that disagree.

## Animate a theme switch as a system

1. Animate roles, not tokens one by one: every text role moves with its surface so pairs stay valid.
2. Stage the background before or with the foreground; never change text before its background, which creates a low-contrast interval. Check the whole switch with `scripts/contrast_timeline.py` on the real pairs.
3. Use one interpolation path per role (`references/temporal-colour-interpolation.md`); Oklab avoids the muddy midpoints of independent sRGB tweens.
4. Avoid luminance overshoot and stacked brightness changes (theme plus camera exposure plus a flash of a new image). A full-screen change from dark to light is a large-field luminance step: give it a controlled duration and easing, offer an instant or static alternative, and screen it if it repeats (`references/contrast-luminance-and-flicker.md`).
5. Swap imagery and illustration as variants rather than inverting them; photographs and brand art have their own colour.
6. Test a system theme change in the middle of an interaction: focus, selection and in-progress states must survive.

## Adjust reversed type and symbols

Light marks on dark backgrounds look heavier: strokes spread, counters fill and fine gaps close, more so at high display luminance. Dark marks on light backgrounds can look thinner.

1. Compare dark-on-light and light-on-dark versions at delivered size and display brightness for apparent weight, counter openness and edge spread.
2. Diagnose separately: disappearing strokes (too thin or too low contrast), filled counters (spread) and a general weight gain call for different fixes.
3. Make a separately adjusted reverse form when inversion changes the read: a lighter weight or grade, slightly opened counters and spacing, or a different symbol variant. Increasing weight, reducing weight or grade, and increasing size solve different failures; choose by the one observed.

## Check what hosts and clients do to the colours

Delivery hosts transform colours after you hand them over.

- **Client inversion:** some mail and messaging clients invert images or colours in dark mode, fully or partially. A dark logo becomes invisible, a white matte becomes a glaring rectangle, a red warning turns cyan.
- **Exposed mattes:** an asset flattened onto white shows a white box on a dark page; a halo of light pixels rings an antialiased edge.
- **Embedded imagery and themed sections:** a light card inside a dark page, or the reverse, needs the asset that matches its local surface, not the page's theme.

Inspect the delivered asset in each context it will appear in, then fix the asset (transparent edges composited correctly, per-theme variants selected with `prefers-color-scheme` and a picture or source swap) or the colour roles, and recheck the final rendered state.

## Adapt to user settings and forced colours

- Honour increased contrast (`prefers-contrast: more`), bold text, button shapes, reduced transparency and non-colour state cues by changing real properties, and test the platform's actual result; a custom theme may not override host settings the way you expect.
- Forced colours (`forced-colors: active`) replace author colours at paint time with system colours (`Canvas`, `CanvasText`, `LinkText`, `Highlight`, `HighlightText`, `ButtonFace`, `ButtonText`, `GrayText`), and drop shadows and background images. Keep boundaries, focus and selected states visible with borders and outlines in system colours, and use `currentColor` in inline SVG. An author-designed high-contrast theme is a different mechanism; test both.

## Failure modes to catch

- A dark theme made by inverting the light one.
- Text that changes before its background during a theme switch.
- A shadow-only elevation system that disappears in dark mode.
- Light-on-dark type left at the light theme's weight.
- A white matte or inverted logo revealed by a client.
- States carried only by colour or shadow, lost under forced colours.

## Completion checks

- [ ] Each polarity has its own tones, surfaces, accent strength and depth cue serving the same hierarchy.
- [ ] Elevation uses the target framework's model and every surface keeps text contrast.
- [ ] The theme switch keeps every used pair readable throughout and has a static alternative.
- [ ] Reversed type and symbols were judged at size and adjusted where needed.
- [ ] The delivered asset was checked in each host context, user setting and forced colours.
