# Temporal Colour Interpolation

> **Load when:** a colour, palette or gradient changes over time and the path between keys has to be chosen, inspected or built: state transitions, palette morphs, animated gradients, colour pulses, overlapping inks or paints, and how fast a colour may change.

## Name the operation the transition stands for

The keys do not decide the path; the meaning of the change does.

| The change is | Interpolate in | Typical failure if done elsewhere |
|---|---|---|
| one light fading into another, an exposure ramp, a dissolve between lit images | linear RGB (light adds) | encoded-sRGB mixing darkens the middle |
| a design colour changing state (button, badge, theme token) | Oklab, for an even lightness change with no hue detour | sRGB mixing dips and greys out between complementary hues |
| a deliberate journey around the hue circle (sunrise sky, a mood shift, a rainbow sweep) | OkLCh with an explicit hue method | Oklab cuts straight through grey |
| transparent inks or filters overlapping | multiply in linear light | additive or screen mixing gives the wrong overlap |
| opaque paint mixing (blue and yellow making green) | a pigment model in the compositing tool (Kubelka-Munk or spectral) | RGB blends give grey or purple where paint gives green |

A perceptual path is a design choice about how the change looks; it is not a physical model of light or pigment. For pigment-like overlaps, test the overlap colours against real painted or printed swatches and keep the pigment operation in the compositing stage, where the layers are.

## Sample the path and look between the keys

Endpoints that pass can hide a bad middle: a grey interval, a brightness pulse, a hue detour, an out-of-gamut excursion, or a moment of low text contrast.

1. Write the keys as a spec (`assets/script-specs.json` has a starting one) with times, colours, optional alpha, the space, the hue method and easing.
2. Run `scripts/colour_interpolate.py spec.json`. For every sample it reports the colour in the output space, whether that space can show it (and the mapped value when not), Oklab lightness, chroma and hue, WCAG luminance and contrast against an optional background. For the whole path it reports lightness dips or bulges against the straight line between the keys, intervals that pass near grey, total hue travel, step evenness and the lowest contrast.
3. Add `"compare": ["srgb", "srgb-linear", "oklab"]` to see the same keys through other spaces; choose the space by what the path does.
4. Look at the sampled strip at delivered size and watch it at speed. Numbers find the problem; eyes decide whether it matters.

Rules the script applies, which a hand-built path must also follow:

- **Hue methods** (CSS Color 4): `shorter` takes the short way round, `longer` the long way, `increasing` and `decreasing` force a direction. Choose deliberately when a path crosses 0 degrees.
- **Achromatic keys** have no meaningful hue: a key at or near grey takes the other key's hue, so a fade from grey to red does not swing through magenta.
- **Alpha** interpolates premultiplied by default, so fading a colour to transparent does not pass through a dark or grey fringe; `transparent` is transparent black and premultiplication keeps it from greying the colour.
- **Easing** shapes each segment's progress (CSS keywords or a cubic-bezier); it changes the timing of the path, not its route.

## Stage colour change with the rest of the motion

- Colour change can lead, accompany or follow a change of form or position. When everything peaks at once, salience piles up; offsetting the colour change slightly often reads more clearly.
- State feedback must keep its truth: a confirmation colour arrives when the state is real, fast enough to feel responsive, and does not fade so slowly that the old state still reads.
- Separate an illumination change (light dims, shadows deepen, highlights move) from a material or albedo change (the surface itself becomes red) and from an exposure change (everything scales). They look different in motion; do not fake one with another unless the style says so.
- Large areas changing colour quickly can flash: screen the rendered frames (`references/contrast-luminance-and-flicker.md`).

## Build and check animated gradients

Gradients change in two dimensions at once: along their length and through time.

- **Stop identity:** give every stop an id that persists across keyframes. A stop that appears, disappears or crosses another makes the gradient jump unless that is the event.
- **Positions:** CSS raises a stop placed before an earlier one to the earlier position; equal positions make a hard stop (often intended); positions outside 0..1 behave differently across hosts.
- **Colour between stops:** sample the gradient in its interpolation space; the same rules about dips, grey passages and gamut apply along its length.
- **Banding:** a slow, wide gradient quantised to 8 bits shows bands; the widest band of identical 8-bit colour at the delivered width tells you where. Add fine dither or noise at delivery, deliver 10-bit, or shorten the span.
- **Rate of change:** the largest per-position change between frames, as deltaEOK per frame and per second, shows where a gradient changes uncomfortably fast.

`scripts/gradient_stop_lint.py spec.json --render strip.png` checks all of these and writes one row per frame to look at.

Building: SVG and most players interpolate stop colours in sRGB between whatever values they are given. `scripts/colour_light_builder.py gradient` pre-samples each stop's path in the chosen space and writes `values` with `keyTimes`, animates stop offsets when positions move, maps out-of-gamut samples into sRGB and counts them; it also builds alternating and looping gradients at an angle. For CSS, register the colour as a custom property (`@property`) so it can be animated, or rely on native `linear-gradient(in oklch ...)` interpolation where the browser supports it; `colour_light_builder.py transition --css` writes both, plus the pre-sampled fallback that looks the same everywhere.

## Measure how fast colour changes

For a timed colour sequence, `scripts/deltae_sequence.py` reports each step and its rate per second in the metric you choose, the distance from a reference colour, the path length and where the largest step and rate occur; limits you set (`maximum_step`, `maximum_rate_per_s`) fail only that authored limit. Use it to keep a palette morph or a looping colour cycle smooth, to find the frame where a transition jumps, or to compare two candidate paths.

## Failure modes to catch

- Choosing the space by habit, not by the operation.
- Judging endpoints only; a grey or dark midpoint, or a hue detour, appears between them.
- A hue path that takes the long way by accident when crossing 0 degrees.
- A fade to transparent that passes through a dark fringe.
- Gradient stops that swap places or pop in.
- Banding in a slow wide gradient.
- Faking an illumination change with an albedo change, or the reverse.

## Completion checks

- [ ] The space and hue method follow from what the transition stands for.
- [ ] The path was sampled and inspected between keys (lightness, grey passages, hue travel, gamut, contrast).
- [ ] Gradient stops keep identity, banding was checked at delivered width, and change rates are comfortable.
- [ ] The built asset was viewed at speed after final display transform and encoding.
