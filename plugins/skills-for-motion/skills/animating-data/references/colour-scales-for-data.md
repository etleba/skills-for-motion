# Colour Scales for Data

> **Load when:** choosing or checking colours that carry data: category colours, a sequential ramp for ordered magnitude, a diverging scale around a meaningful midpoint, mark and label contrast, colour-vision deficiency, light and dark themes, forced colours, or colours that must survive a transition.

## Contents
- Pick the scale type from the data
- Work in OKLab
- Categorical colours, one at a time
- Sequential ramps
- Diverging scales
- Mapping values to colours
- Contrast of marks and labels
- Colour-vision deficiency
- Context, surround and saturation
- Themes, host settings and forced colours
- Colour through a transition
- Failure signatures
- Completion checks

## Pick the scale type from the data

| Data | Scale | Must hold |
|---|---|---|
| unordered categories | categorical | every pair that appears together stays distinguishable, with a second cue |
| ordered magnitude from low to high | sequential | lightness runs one way; steps visible across the real range |
| deviation from a meaningful reference (zero, target, average) | diverging | neutral centre at the reference; balanced arms |

A diverging scale needs a reference that means something; without one, use a sequential ramp. A blue/orange pair alone does not specify a mapping: the midpoint, the normalisation and the range do.

## Work in OKLab

Interpolate and compare colours in OKLab (perceptual lightness and opponent axes), never in encoded RGB or HSL, whose "lightness" does not track what people see. Keep each coordinate's meaning: encoded display RGB for files, linear light for blending and compositing, OKLab for perceptual steps. `scripts/data_colour_scales.py` does its interpolation and distances in OKLab and fits out-of-gamut colours into sRGB by reducing chroma while keeping lightness and hue (it reports how many classes it had to fit).

## Categorical colours, one at a time

Build the set incrementally:

1. List the categories that will appear together and the backgrounds they sit on.
2. Add one candidate colour.
3. Compare it with every colour already accepted, normally and under protanopia, deuteranopia and tritanopia, and with each background.
4. Reject or change it if it collides; accept it otherwise.
5. Repeat. Stop adding hues long before the eye runs out: past five to seven, add shape, labels or position instead.

`data_colour_scales.py categorical --input spec.json` runs this loop on candidates in the order given:

```json
{"colours": ["#1b9e77", "#d95f02", "#7570b3", "#e7298a"], "backgrounds": ["#ffffff", "#0d1117"],
 "min_distance": 0.1, "min_contrast": 3.0}
```

It reports, for each candidate, its nearest accepted colour, the distance and under which vision it is closest, its contrast on each background, the decision, and the accepted pairs that still need a second cue. Give those pairs distinct shapes, direct labels or fixed positions. Keep the same colour for the same category in every view, and check category colours against the product's own semantic colours: a brand red and an error red collide even when each is familiar.

## Sequential ramps

A sequential ramp must keep order everywhere the data go:

- **lightness runs one way** from the lowest class to the highest, normally and under each simulation; a hue-only ramp (rainbow) can reverse or show false boundaries;
- **neighbouring classes stay visibly apart** across the real data range, not only at the ends; fewer classes beat steps nobody can see;
- **the class nearest the background** stays distinguishable from it, or the marks get an outline;
- **spatial and temporal use both matter**: a heatmap shows the ramp side by side; a value changing over time shows it in sequence, where uneven steps read as sudden jumps.

`data_colour_scales.py sequential --input spec.json` interpolates the stops to `classes` in OKLab, or generates a single-hue ramp from lightness and chroma ends:

```json
{"stops": ["#f7fbff", "#6baed6", "#08306b"], "classes": 6, "background": "#ffffff", "min_step": 0.04}
{"generate": {"hue": 250, "lightness": [0.95, 0.30], "chroma": [0.02, 0.12]}, "classes": 7}
```

It FAILs when lightness reverses in any view and warns when steps fall below `min_step` or a class nearly vanishes into the background. To build a tonal palette for several uses, start from the lightness stops those uses need, fit chroma to what the gamut allows at each lightness, and validate the foreground and background pairs the palette will really use.

## Diverging scales

Choose the midpoint from the data's meaning (zero change, the target, the national average), make the centre neutral, and make both arms darken away from it at the same rate.

`data_colour_scales.py diverging --input spec.json`:

```json
{"mid": "#f7f7f7", "low": ["#92c5de", "#0571b0"], "high": ["#f4a582", "#ca0020"], "classes_per_arm": 4}
```

It warns when the centre is tinted, when the arms differ in lightness at equal distance (one direction would look stronger than the data), or when an arm does not darken steadily, and FAILs when the two ends come within 0.1 of each other under any vision (red-green arms commonly do under deuteranopia: change one arm's hue).

## Mapping values to colours

`data_colour_scales.py map --input spec.json` assigns each value its colour, with the domain and the midpoint stated:

```json
{"kind": "diverging", "domain": [-10, 40], "midpoint": 0, "symmetric": true,
 "mid": "#f7f7f7", "low": ["#0571b0"], "high": ["#ca0020"], "values": [-10, 0, 12, 40, null]}
```

- **Symmetric normalisation** uses the larger reach on both sides, so equal colours mean equal distances from the midpoint; the shorter arm never reaches its darkest colour.
- **Per-arm normalisation** stretches each arm to its own extreme; it shows more contrast on the short side but breaks that equality, and the report warns: say so in the legend.
- Missing values get the declared missing colour (and a pattern or label in the drawing), never the colour of zero.
- Values outside the domain take the end colour and are reported; widen the domain or show them as extreme.

## Contrast of marks and labels

Measure contrast on the colours actually composited on screen, after transparency, over every background a mark crosses:

- text and value labels: 4.5:1 (3:1 for large text);
- graphical objects needed to understand the chart (bars, lines, points, the boundary of a state): 3:1 against what they sit on;
- a label inside a bar or over an interval band is measured against the bar or band, not the page.

When a pair fails at some moment of a transition, find that interval and change a real colour, add a supporting surface behind the label, or move the label, then measure again.

## Colour-vision deficiency

Simulate with a named model and severity: `data_colour_scales.py` uses Machado, Oliveira and Fernandes (2009) at severity 1.0 for protanopia, deuteranopia and tritanopia, in linear sRGB. A simulation is a model, not a viewer: anomalous trichromats see more than the dichromatic endpoint, and the tritan model is the weakest. Check every state and every encoded value that must stay distinct, then fix the failing relationship with a second cue (shape, label, position, pattern) or a revised palette. Retest recognition at the delivered size: small marks need far larger colour differences than swatches.

## Context, surround and saturation

- **Surround changes colour.** A thin line or small mark crossing a dark band, a gridline or a saturated neighbour changes apparent colour. Compare a mark in its real surround, on a neutral surround and at its real size; separate it, quiet the surround or adjust it.
- **Saturation attracts.** At equal measured luminance a saturated colour looks brighter and draws attention; a saturated category can dominate a chart. Balance with area, chroma or surrounding values when an accent takes over unexpectedly.

## Themes, host settings and forced colours

- **Design light and dark separately** around the same hierarchy: choose foreground tones, background layers and accent strength for each polarity, then compare real content and transitions. Inverting a light chart reverses emphasis.
- **Bind colours to roles** (series 1, selected, error, interval band, missing) and resolve them per theme; check every role pair in every theme, including during interpolated transitions.
- **Host settings** (increased contrast, bold text, button shapes, non-colour cues) must be tested on the real platform; a custom theme may not honour them.
- **Forced colours** (high-contrast modes) remove fills and shadows at paint time. Keep meaning with outlines, patterns, direct labels and system colour roles; check that selected and focused states survive.
- **Client inversion** of exported chart images (some mail and chat clients) can expose white mattes and reverse semantic colours; ship themed variants or a transparent-safe treatment and check the delivered result.

## Colour through a transition

A category keeps its colour through every stage; a reclassified entity changes colour as a labelled step, not by a smooth hue blend through unrelated categories. When a value moves along a sequential scale, interpolate the colour in OKLab so intermediate colours stay on the ramp. A diverging midpoint never moves during an animation.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Two categories merge for some viewers | hue-only distinction | `categorical` collision report; second cue |
| A heatmap shows a false boundary | uneven or reversing ramp | `sequential` monotonic and step checks |
| One side of a diverging map looks stronger | unbalanced arms or per-arm stretch | `diverging` balance; symmetric mapping |
| Missing cells look like zero | missing coloured as a value | missing colour plus pattern |
| A label passes contrast on white but fails inside its bar | measured on the wrong background | measure composited pairs |
| A chart turns illegible in high-contrast mode | meaning carried by fills | outlines, patterns, labels |

## Completion checks

- [ ] The scale type matches the data; a diverging midpoint has a stated meaning.
- [ ] `data_colour_scales.py` was run on the real palette and its FAILs resolved.
- [ ] Pairs needing a second cue have one; colours are consistent across views.
- [ ] Marks reach 3:1 and labels 4.5:1 on what they actually sit on, in every theme.
- [ ] Forced colours, host settings and client inversion were checked or reported NOT RUN.
