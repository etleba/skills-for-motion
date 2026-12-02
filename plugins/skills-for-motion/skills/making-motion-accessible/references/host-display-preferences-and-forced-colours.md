# Host Display Preferences and Forced Colours

> **Load when:** the viewer's system can change how the work looks: forced colours or Windows high contrast, increased contrast, reduced transparency, bold text, button shapes, "differentiate without colour", dark mode, text scaling, or a client that inverts or re-themes images; when blur, translucency or shadows carry depth or state; or when theme and brand variants are being delivered.

## What the host can change

| Setting | What it does | What to verify |
|---|---|---|
| forced colours (Windows high contrast and similar) | replaces authored colours with system colours at paint time; backgrounds, shadows and many fills disappear | boundaries, focus, selection and meaning survive |
| increased contrast (`prefers-contrast: more`) | asks for stronger separation; some platforms swap their own system colours | your tokens respond, focus and borders hold |
| reduced transparency (`prefers-reduced-transparency`) | replaces translucent or blurred surfaces with opaque ones | the opaque form keeps hierarchy, layer order and operation |
| dark mode (`prefers-color-scheme`) | selects a theme | both themes designed and checked (see colour reference) |
| bold text, button shapes, differentiate without colour, reduce white point (iOS) | system-wide weight, underlines on tappable text, shapes and labels on colour-coded elements, dimmer colours | state cues are not colour alone; layout survives bolder text |
| high contrast text, colour correction, font scaling (Android) | outlines on text, system colour compensation, non-linear scaling to 200% | text in scalable units, outlined text stays readable |

Do not assume that a custom theme overrides the host correctly. Test the actual platform result, keep the user's choice, and tie each host preference to the real design property it affects (a focus ring, a selected state, a label), not to a global filter.

## Forced colours

Under forced colours the browser repaints text, borders, backgrounds and links with a small set of system colours (`Canvas`, `CanvasText`, `LinkText`, `ButtonText`, `ButtonFace`, `Highlight`, `GrayText` and so on). Shadows are removed, background images and many fills are dropped, and anything that told states apart by background colour alone loses the distinction. Geometry stays; cues vanish. Adapt the design, do not fight the mode:

- Give every control and state a cue that is not a background colour: a border (a transparent border becomes a visible one under forced colours), an outline, an underline, text or a shape.
- Use `currentColor` and system colour keywords for strokes, fills and text in inline SVG, so icons follow the forced palette. Keep selected, focused, disabled and current states visible in the forced palette.
- Draw focus with an outline, not only a box-shadow, so it survives.
- Treat `forced-color-adjust: none` as an exception that you then own, and test.
- An author-designed increased-contrast theme is a different mechanism from forced colours. Test both.
- An image badge is usually left as it is or inverted; check that it stays legible.

Test with `scripts/rendered_state_check.py page index.html --modes default,forced-colors --screenshots shots/`. The script emulates forced colours in a headless browser through the DevTools protocol, confirms the mode actually applied, lists the interactive elements that have no border, outline or underline to show under it (`forced-colors-lost-boundary`), and saves a picture of each condition. Look at the picture: on a test page the status chips with no border disappeared completely and the dark header sank into the black canvas, which the list alone describes less clearly. `scripts/host_preference_lint.py` finds, in the source, states styled by colour or background alone with no forced-colours rule.

## Reduced transparency and blur

Replace translucency and blur with an opaque treatment when the person asks (`prefers-reduced-transparency: reduce`) and whenever the background destroys legibility. Keep the layer order and the depth cues through the transition, and keep the panel's content, hierarchy and operation: an opaque equivalent is not a panel with the contents dropped. Provide the opaque form where blur is unsupported, too. `rendered_state_check.py page ... --modes reduced-transparency` emulates the preference, and the lint reports backdrop blur with no preference or forced-colours rule.

For translucent or blurred foreground surfaces over a moving backdrop, a still-frame contrast check is not enough: adjust blur, tint or opacity and the foreground treatment until the worst frame is readable, test adverse frames and overlapping states, and keep an opaque alternative for when transparency is unavailable. More blur does not by itself create luminance separation, and several stacked translucent layers can obscure the content the effect was meant to relate. Measure text over the moving backdrop with `contrast_check.py frames` (see the colour reference).

## Depth, state and weight without the usual cues

Perceived depth comes from surface tone, key and ambient shadow, inset or bevel cues and translucent response. Pair them on purpose: tonal elevation survives where a shadow is weak, borders survive where fills vanish, and translucency has different legibility, compositing and performance costs. Test the changing surface and background conditions and the overlapping states, then test again with transparency and shadows off.

Adapt to increased contrast, bold text, button shapes and non-colour state cues by checking that focus, selection, labels and animated symbols stay identifiable under user customisation. Layouts must survive bolder and larger text (see targets and text scaling). Under increased contrast, either let the platform's own colours take over or give an author-designed higher-contrast token set under `@media (prefers-contrast: more)` where brand colours would otherwise fall under their ratio; the failure sign is a page that looks the same with the setting on, and the fix is to bind borders, focus and state colours to tokens the query changes. Under bold or larger text the signs are clipped or truncated labels, buttons that wrap onto two lines and animated symbols that overlap their labels: remove fixed widths and heights from text containers and check again. Emulate increased contrast with `rendered_state_check.py page ... --modes contrast-more` and look at the picture; bold text and button shapes are operating-system settings, so test them on the device or report them NOT RUN.

## Theme and brand variants

A variant changes the intended expression channels (colour, type, density, timing) and resolves inherited values in an order the system writes down (for example base tokens, then theme, then brand variant, then component overrides); host preferences such as forced colours act on the result afterwards, at paint time. Decide which behaviour and recognition cues must persist across variants, and allow layout or timing to change where the direction needs it. Test the combinations that will be delivered, including a variant under each host preference above: a constrained set of values still needs combination-level proof, and arbitrary pairings are not guaranteed coherent.

## Delivered assets in hosts that re-theme them

An animated badge, graphic, email asset or interface transition can acquire a white rectangle, an unreadable label or a reversed meaning after delivery. Inspect the delivered asset in each supported host context: full and partial client inversion, exposed mattes and halos, embedded imagery, and locally themed sections. Correct the asset (matte per theme, a `<picture>` pair, opaque edges) or the roles applied, and retest the final rendered state. A source palette or a transparent preview does not prove the host result.

## Limits of the emulation

The browser check emulates web preferences in one engine. The operating-system settings (Dynamic Type, Reduce White Point, platform colour filters, native high-contrast themes) and other engines are not covered; report them as NOT RUN unless someone tested them on the platform.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| controls vanish under forced colours | state shown by background or shadow only | border, outline, underline or text cue |
| focus ring gone in high contrast | drawn with box-shadow | use outline |
| opaque version has lost content | translucency was carrying the layout | rebuild hierarchy in the opaque form |
| blurred panel unreadable on one frame | tested on a still | find the worst frame; add tint or an opaque base |
| badge shows a white box in dark mode | matte baked for light | matte per theme or `<picture>` pair |
| variant passes alone, fails with the preference | combination untested | test delivered combinations |

## Completion checks

- [ ] Forced colours, increased contrast, reduced transparency and dark mode were emulated where the host applies them, and the pictures were looked at.
- [ ] Every state and boundary has a cue that is not a background colour or shadow.
- [ ] Opaque alternatives keep hierarchy, layer order and operation.
- [ ] Delivered assets were inspected in each re-theming host, and operating-system settings not tested are marked NOT RUN.
