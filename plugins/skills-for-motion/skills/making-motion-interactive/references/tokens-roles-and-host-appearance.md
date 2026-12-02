# Tokens, Roles and Host Appearance

> **Load when:** binding colour and motion values to roles so a theme, density or motion-preference change keeps the intended relationships; checking contrast, colour-vision confusion and colour transitions on resolved values; building palettes and interpolation paths; translating a composite style to another platform; migrating old values to new tokens; making themes and brand variants; or checking what a host (dark mode, forced colours, increased contrast, client inversion) does to a delivered interface or asset.

A token is a name for a role, not a value. The value can change with theme, density and motion preference; the relationship the role stands for must survive each change.

## 1. Bind values to roles and resolve them

Bind each colour to a meaningful foreground and background pair, a state or an emphasis, and each motion value to its component use (a feedback duration, an entrance easing, a travel distance). Keep the raw values and their units inspectable. Name the context explicitly (theme, density, reduced motion) and resolve to the values that will actually render. Add a level of indirection only when it enables a real variation; an alias referenced once and never overridden is clutter. A name such as `emphasis` does not specify the motion: its trigger, property, duration, easing and limits must stay explicit.

`python scripts/token_resolver.py tokens.json --mode resolve` (input shape: `assets/token-set.schema.json`) resolves aliases through the chosen contexts and reports a reference to an undefined token, a loop of references, a token whose type differs from the one it points at, an unreadable value, and overrides of tokens that do not exist. Durations normalise to milliseconds and dimensions to pixels (`rem_px` sets the root size), so a mix of seconds and milliseconds cannot slip through.

## 2. Check contrast on what actually renders

Contrast is a property of resolved, composited colours, state by state and theme by theme (default, hover, pressed, selected, focus, disabled, error), not of the palette.

- Calculate the WCAG ratio from correctly decoded colour values, apply the criterion that fits the content and its size, and retest after compositing, transparency and delivery. When a pair fails, find the pair or the time interval, and change an actual colour, the supporting surface or the readable state.
- Composite alpha first: a translucent foreground over its surface, and that surface over what is behind it, blended in encoded sRGB as browsers blend.
- Evaluate text with a polarity-sensitive model (APCA) when you use one: keep its signed result (positive for dark on light, negative for light on dark), its version and the size and weight assumptions, and never mix it with a WCAG ratio as if they were the same scale.
- Check non-text boundaries and states at their own limit (3:1), not only text.

`python scripts/token_resolver.py spec.json --mode contrast` takes pairs (`fg`, `bg`, `min_wcag`, `min_apca`) and a list of context sets to check, and reports the ratio and signed Lc per pair per context (APCA-W3 0.0.98G-4g).

**Transitions.** A pair that passes at both ends can fail in the middle. Swapping foreground and background colours through sRGB passes through a near-1:1 contrast. `--mode interpolate` samples the path in sRGB, linear light or OKLab and reports the lowest contrast and the surface hue drift. Stage the change so text is hidden or held where it dips, or change the foreground earlier or later than the surface.

## 3. Check colour vision and add a second cue

Simulate the relevant deficiencies with an identified model and severity (`--mode cvd` uses Machado, Oliveira and Fernandes 2009 at severity 1.0 for protan, deutan and tritan) and compare whether essential states and encoded values stay distinguishable (distance in OKLab, with a stated limit). Fix a failed pair with a redundant cue (shape, label, position or pattern) before, or as well as, a new palette; use evidence from real users where it exists, since a simulation shows which pairs collapse, not what a person sees.

Build categorical colours one at a time: add a candidate, compare every required pair against its background and under the simulations, change or remove collisions, and attach a stable non-colour identifier to each category.

## 4. Choose colour coordinates for the operation

Use a coordinate system that fits the job and convert explicitly, keeping the meaning and range of each.

| Operation | Coordinates |
|---|---|
| Storing and specifying a display colour | Encoded display RGB |
| Blending light, filtering, anti-aliasing | Linear light |
| Editing lightness, chroma or hue; interpolating; building palettes | A perceptual space (OKLab, OKLCH, or an appearance model such as CAM16 or HCT) |
| Predicting appearance under a viewing condition | An appearance model with stated conditions |

- **Interpolation.** Choose the space for the transition you mean, then look at the intermediate hue, lightness and chroma, not only the endpoints; a straight sRGB line between saturated colours can go grey or shift hue. Compare perceptual interpolation with the light or pigment mixing you actually intend.
- **Luminance ramps.** A brightness ramp does not preserve apparent hue; compare endpoints and intermediate values on the target display.
- **Out of gamut.** Bring a colour into the destination gamut by reducing chroma while holding lightness and hue as far as the algorithm allows: bracket the feasible chroma, search it, and handle the endpoints, tolerances and the encoded output explicitly.
- **Tonal palettes.** Build from the required uses and lightness stops, fit the chroma envelope to the real gamut and the accent strength you want, inspect the spacing of the steps, and validate the foreground and background pairs the palette will really use.
- **Seed-derived role palettes.** When a platform scheme derives roles from a seed colour in HCT, generate the palette from the seed, assign roles by tone under the scheme version in use (the tones for each role differ between schemes and versions, so read them from the scheme you ship), and inspect the achieved chroma, tone and rendered contrast rather than substituting a hue rotation.
- **High-range sources.** When bright or HDR content must sit in a limited display range, map it deliberately, balancing local contrast, highlight behaviour, colour and halos, and check the standard-range result.

## 5. Design light and dark separately

Choose foregrounds, background layers, accent strength and depth cues for each polarity around the same hierarchy; do not invert a theme. Compare real content and transitions in both. Test readability under representative ambient light, display brightness, viewing angle and display mode, separating a controlled colour proof from ordinary use: look for lost saturation, veiling glare, white-point adaptation, smearing of dark tones and altered apparent depth before changing the palette.

## 6. Check what the host does

- **Increased contrast, bold text, button shapes and non-colour state cues:** adapt to the host's settings and test the real platform result; a custom theme does not necessarily override them correctly.
- **Forced colours:** at paint time the system replaces author colours. Use system colour keywords for borders, focus, selected and disabled states, preserve essential boundaries when shadows and backgrounds vanish, and test it. An author-designed high-contrast theme is a different mechanism.
- **Client inversion and dark-mode transformation of delivered assets:** inspect what the host does in each supported context, including full and partial inversion, exposed mattes, embedded images and locally themed sections. A transparent preview or a source palette does not prove the final result. Correct the asset or the applied roles and retest the final rendering. Capture both schemes with `python scripts/browser_frame_capture.py capture --url page.html --out-dir dark --times 0 --dark` and compare with `compare`.

## 7. Motion tokens and presets

Bind each motion token to its use, resolve it per context (including reduced motion, where durations may become 0 or the property changes), and diagnose missing, cyclic or mismatched bindings. Audit a preset before reusing it: its unit, path, easing, duration, overshoot, blur and the hierarchy it implies. Replace the assumptions that conflict with this component's meaning or motion identity and test the adapted result.

## 8. Translate a composite style

A shadow stack, a gradient, a typography style or a transition has several fields and an order. When you move it to another representation, keep the units, the order of layers, every supported field and handle unsupported properties explicitly, then render and compare. `--mode translate` converts a shadow, transition, typography or linear-gradient composite to CSS, and a shadow or transition to SwiftUI, and lists what has no equivalent (a spread, an inset, per-property timing). Typography keeps its feature and variation settings. Render the result beside the original (`browser_frame_capture.py capture` then `compare`) rather than trusting the text. For each property listed as having no equivalent, approximate it (a second shadow layer for a spread, an inner element for an inset, separate animations for per-property timing) or drop it and record the visible difference; where the target cannot hold the composite at all, deliver it as an image or a Lottie layer instead.

## 9. Migrate old values to new tokens

A renamed value, a changed unit and a changed behaviour are three different transformations. Keep the original reversible, and find the cases that need a real behavioural or structural change rather than a text swap. `--mode migrate` applies a mapping (`to`, optional `scale`, `behaviour_change`) to the uses you found, writes the reverse mapping, warns when several old tokens merge into one (the reverse is then ambiguous) and lists the uses that need a rendered before-and-after. Compare rendered states before accepting the replacements.

## 10. Themes, brand variants and tuning controls

Build a variant by changing the intended expression channels and resolving inherited values in a known order. Decide which behaviours and recognition cues must persist, allow context-specific layout or timing where the direction needs it, and test the combinations that will be delivered. For a tuning panel, expose controls that mean something (useful ranges, resets, comparisons, debug views) and state the precedence of a local override over a global one.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Text fails after a theme switch | Role bound to a literal | Bind to the role; recheck each theme |
| Label unreadable mid-transition | Pair swapped through a low-contrast midpoint | Stage the change; check `interpolate` |
| Two states look the same to some viewers | Colour-only distinction | Add a shape or word |
| Palette changes hue in the middle | Interpolated in sRGB | Interpolate in a perceptual space |
| Border vanishes in forced colours | Drawn with a shadow | Use a system-colour border |
| Delivered badge gets a white box in dark mode | Host inversion not tested | Test each host context |
| Migration changes motion | Name swapped, unit not scaled | Scale and compare rendering |

## Completion checks

- [ ] Roles resolve per context with no missing, cyclic or mismatched tokens.
- [ ] Contrast was checked on composited values for every state and theme, and across transitions.
- [ ] Essential states carry a non-colour cue and survived the colour-vision simulations.
- [ ] Palettes and paths were built in a suitable space and inspected between the ends.
- [ ] Host settings and forced colours were tested on the real platform.
- [ ] Composite translations and migrations were rendered and compared.
