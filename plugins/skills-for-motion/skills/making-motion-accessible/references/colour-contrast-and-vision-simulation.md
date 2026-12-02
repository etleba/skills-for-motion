# Colour, Contrast and Colour-Vision Simulation

> **Load when:** text or marks must stay readable while colour, background, opacity or light change; when contrast has to be measured on real frames or composited colours, with WCAG ratios or APCA; when states, categories or scales are colour-coded and must survive protan, deutan, tritan or reduced-acuity viewing; or when light and dark themes, colour sequences or saturated accents are being designed.

## Contrast on the colours as displayed

Measure what is on screen: decode sRGB correctly (threshold 0.04045), composite any transparency over the real background first (in encoded sRGB, as browsers do), and measure again after theming, compositing, scaling and encoding. Choose the criterion for the content and its size.

| Content | WCAG 2.2 ratio |
|---|---|
| normal text | 4.5:1 (SC 1.4.3) |
| large text, 24 CSS px or larger, or 18.66 px (14 pt) bold | 3:1 |
| marks and controls that carry meaning (icons, chart marks, focus indicators, state colours) | 3:1 (SC 1.4.11) |
| enhanced text | 7:1, large 4.5:1 (SC 1.4.6) |
| placeholder text | the full text ratio; do not soften it because it is secondary |

- **Pairs.** `scripts/contrast_check.py pairs.json` takes foreground and background colours (with `fg_alpha`, `size_px`, `bold`, `role` text or non-text and a `use`), gives the composited colour, the WCAG ratio and whether it passes, the APCA value and the level reached, and checks each state colour against each theme background at 3:1. `--enhanced` asks for 7:1.
- **Through time.** Text over video, a gradient or a changing surface can pass on one frame and fail on another. `scripts/contrast_check.py frames clip.mp4 --fg "#ffffff" --bg-region 40,150,420,60 --size-px 36` measures the text colour against the pixels behind it in every frame (the worst pixel in the region: the 95th percentile when the text is lighter, the 5th when darker; `--bg-stat mean|p5|p95` changes it; `--fg-region` reads the text colour per frame when it fades). It lists the failing intervals with their times, the worst ratio and the range of background luminance that would pass. Choose a region on the background beside the text, not on the glyphs, and not the whole frame: a whole-frame average hides the local failure.
- **Fix.** Find the failing pair or interval, then change an actual colour, add a supporting surface (scrim, backplate, outline), keep the background inside the allowed range, or alter the readable state. Do not argue with the number.

## APCA, kept apart from the WCAG ratio

APCA is a polarity-sensitive lightness contrast: dark text on light and light text on dark give different values. The scripts report the signed Lc of APCA-W3 0.0.98G-4g and name the version. Published guidance levels for use: about Lc 90 for preferred body text, 75 minimum for body text, 60 for content text, 45 for headlines and large text, 30 for spot-readable text and 15 for non-text elements. APCA is not part of WCAG 2.2, WCAG 2.2 stays the conformance test, and these levels are a judgement aid that also depends on size and weight (a separate lookup).

Why report both: WCAG 2 over-reports legibility for pairs of dark colours and can fail light text on mid-tone fills that read well. Checked on the scripts: `#797979` on `#110402` passes WCAG at 4.63:1 but its Lc is about -31, far under body level; white on `#e8780a` fails at 2.95:1 while its Lc is about -61; `#888888` on white fails at 3.54:1 with an Lc of about 63. `contrast_check.py` marks pairs whose lighter colour is darker than `#a0a0a0` and flags a pair that passes WCAG but falls under its use level (`apca-below-use-level`). When WCAG fails, the pair fails, whatever the Lc. For dark interfaces prefer softened backgrounds (`#121212` to `#1e1e1e`) and off-white text over pure white on pure black, which can halate for people with astigmatism; avoid thin weights on dark backgrounds, where stroke weight adds to the contrast loss; and look at every dark pair regardless of its ratio.

## Colour-vision deficiency as a design test

Red-green deficiencies are the common ones (about 8% of males and 0.5% of females have some form; deuteranomaly is the most frequent); tritan deficiencies are rare. "Do not use red and green" is not enough: deutans also confuse blue-greens with grey, bright greens with yellows and pale pinks with white; tritans confuse light blues with grey and oranges with red. Blue is the safest single hue and is still confused with grey by tritans and with purple by many red-green deficient viewers.

### Models

| Model | Covers | Use |
|---|---|---|
| Brettel, Viénot and Mollon 1997 (`brettel1997`) | complete dichromacy, protan, deutan, tritan | the reference model, and the one to use for tritan. Colours are projected in cone space onto two half-planes meeting along the neutral axis, anchored at 475 and 575 nm (protan, deutan) or 485 and 660 nm (tritan) |
| Viénot, Brettel and Mollon 1999 (`vienot1999`) | protan and deutan only | a single-plane simplification, quicker, close to Brettel for those two. It is not a tritan model and the script refuses it for tritan. Compare it with Brettel wherever the approximation could matter |
| Machado, Oliveira and Fernandes 2009 (`machado2009`) | anomalous trichromacy and dichromacy, severity 0 to 1 | tabulated matrices at steps of 0.1, interpolated linearly between the two nearest. Its tritan matrices are the authors' shift approximation, not a model of tritanopia |

All run in linear sRGB and clip to the gamut. Severity under `brettel1997` or `vienot1999` blends the dichromat result with the original in linear light: a heuristic, not a measured severity. Severity 1 of Machado is the dichromatic endpoint; lower values model anomalous trichromacy, where a palette often fails well before the endpoint. Many online simulators are not these models (one widely copied matrix was a hack). The runtime implementations agree with DaltonLens to within one level on 4,000 random colours, and the Machado table matches colour-science at its tabulated severities. A simulation is a model of a viewer: it finds distinctions that are lost, it is not a medical diagnosis, and real-user evidence outranks it. A wrong model or encoding, usually in another tool, shows as neutral colours that change (white, black and greys come back unchanged under every model here) or a whole simulation that darkens or lightens: check that the tool converts to linear light first, or use `cvd_simulate.py`. Where Brettel and Viénot disagree on a pair, keep Brettel's result; run Machado at the severity you are designing for as well as at 1.0; and when the models disagree, change the palette to satisfy the strictest result rather than choosing the kindest model.

### Palettes and states

`scripts/cvd_simulate.py palette --colours "#1a7f37,#cf222e,#9a6700,#0969da" --names pass,fail,pending,info --background "#ffffff" --model all` simulates every colour, then gives the CIEDE2000 distance and luminance difference of every pair, and of every colour against the background, for typical vision and each deficiency. It lists pairs that are far apart for typical vision and close under a simulation (`collides-under-simulation`) and pairs that are close even for typical vision. `--min-delta-e` defaults to 10, which suits small and moving marks; large flat areas can accept less. The eight-colour Okabe-Ito set stays at least 11 apart under the protan and deutan models, 8.3 under Brettel tritan and 11.1 under Machado tritan, so a tritan check finds one close pair even in a palette designed for the red-green types.

`cvd_simulate.py image frame.png --output sheet.png --types protan,deutan,tritan --frames 0,10` makes a contact sheet of the original and each simulation (animated images, video and frame folders accepted), and `matrix --type deutan --model machado2009 --severity 0.6` prints the matrix in use.

When a pair collides: add a second cue (shape, label, position, pattern, line style), or change colours so that lightness differs (a difference in L* of about 30 is a working target) and hues come from different confusion families. Then repeat the real task, not just the simulation: a simulation alone does not show that anyone can read the result, and neither does greyscale or one supposedly safe hue.

### Building categorical, sequential and diverging colours

- **Categories.** Add one colour at a time. Compare it with the colours already chosen, with the background, and under all three simulations; remove or alter collisions; give each category a stable non-colour identifier (label, marker, line style). Named palettes (Okabe-Ito, Tol) are candidates to test in context. Category caps and distance values are not universal guarantees.
- **Sequential scales.** Check that the lightness progression is monotonic, steps are distinguishable, and the ramp survives simulation across the actual data range, in space and in time, so a changing value does not seem to reverse or grow a false edge.
- **Diverging scales.** Use them only when a meaningful reference separates two directions; check the centre and both arms for balanced distinction and truthful magnitude. Two hues alone do not define the mapping.
- Low luminance compresses colour differences, so test dark themes separately rather than assuming a light-theme result carries over.

## Roles, themes and transitions

Bind colours to roles (label on fill, value fill per state, text on each, focus, selected, error), resolve each role per theme into actual render values, and check every pair that will be used, including the colours reached while a state changes or a theme switches. A theme switch should change values, not meanings. Design light and dark separately around the same hierarchy: choose foreground tones, background layers, accent strength and depth cues for each polarity and compare them with real content; inverting one palette reverses emphasis and loses depth cues.

## Colour sequences and attention

Across a reel or strip, arrange colour changes against beats, preserve neutral passages, check that associations hold in context, and keep text contrast and flash limits intact through the sequence. A saturated element can dominate a neutral one at the same measured luminance (a brightness-from-chroma effect), so contrast numbers do not capture attention: compare saturated and neutral elements by eye and adjust hue, chroma, area or surrounding values when an accent takes over.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| passes in the editor, fails on the delivered file | contrast measured before compositing and encoding | measure frames of the delivered file |
| text fails for two seconds of a clip | background brightens behind it | scrim, outline or colour change; use `frames` |
| WCAG passes, text looks faint | dark pair, WCAG over-reports | read the Lc; lighten the text |
| status colours merge in a simulation | colour is the only cue | add shape or label; retest |
| tritan collision in a palette tuned for red-green | only red-green checked | run `--model all` |
| dark theme lost distinctions | light palette inverted | design each polarity |

## Completion checks

- [ ] Every text and mark pair meets its WCAG ratio on every background and theme it ships on, through time where it moves.
- [ ] APCA was reported with its version for judgement and kept apart from the ratio.
- [ ] States and categories stay distinguishable under protan, deutan and tritan simulations, name the model and severity, and have a non-colour cue.
- [ ] Light and dark were designed separately and every used pair, including transition colours, was checked.
