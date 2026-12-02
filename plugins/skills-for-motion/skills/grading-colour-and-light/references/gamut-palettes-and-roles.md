# Gamut, Palettes and Colour Roles

> **Load when:** a colour falls outside the destination gamut, a palette or tonal ramp has to be built, Material/HCT colours must match a host, colours have to be bound to roles, states, themes or brands, data needs categorical, sequential or diverging colour, or a limited palette must hold through quantised animation.

## Bring an out-of-gamut colour into the destination

A colour is out of gamut when its encoded channels leave 0..1 in the destination (a P3 brand green in sRGB, a saturated OkLCh ramp, a wide-gamut render going to the web). Decide what to give up, then map deliberately; letting the encoder clip changes hue and lightness unpredictably.

| Method | What it holds | What it gives up | Use when |
|---|---|---|---|
| clip | nothing explicitly | hue and lightness shift, worst on saturated blues and greens | the excursion is tiny, or as the baseline to compare |
| chroma-strict | lightness and hue exactly | chroma, all of it that does not fit | a ramp's lightness structure must survive |
| CSS Color 4 | lightness and hue, approximately | chroma, but accepts a clipped colour within a just-noticeable 0.02 deltaEOK of the reduced one, so more chroma survives near the gamut edge | interface and web colours; matches browsers |
| adaptive-L (Ottosson) | hue | some lightness, moving toward an anchor L0 that depends on lightness and chroma (alpha 0.05), to keep more chroma | very saturated colours where losing chroma would kill the colour more than a lightness change would |

Procedure:

1. Express the colour in OkLCh and test it in the destination (`colour_light_lab.py gamut L,C,h --from oklch --to srgb` runs all four methods and reports the lightness, chroma and hue each gives up and the deltaEOK from the original).
2. Handle the ends first: lightness at or above white maps to white, at or below black to black.
3. For a chroma reduction, bracket the feasible chroma between zero and the requested value and bisect to a stated tolerance; the in-gamut test runs on the encoded destination values.
4. Compare adaptive-L's lightness change with chroma-strict's chroma loss on the real content. A saturated accent may survive better with a slight lightness shift; a text colour or a ramp step usually must keep its lightness. Adaptive-L fails when its lightness shift reorders the steps of a ramp or drops a text or icon pair below its contrast target: map those colours with chroma-strict instead, and recheck the pair's contrast after mapping.
5. Map every sample of a ramp or transition with the same method (`colour_interpolate.py` takes `gamut_method`) and look at the whole ramp after mapping: where the gamut's maximum chroma bends (near the cusp of each hue), mapped chroma can kink and show as a band. Smooth the requested chroma envelope instead of accepting the kink.
6. Check the actual encoded output, after 8-bit or 10-bit quantisation and any player conversion.

## Build a tonal palette from its uses

A tonal palette is a set of lightness steps of one hue family, with chroma fitted to what each step can hold.

1. List the uses: page background, raised surface, border, disabled text, body text, accent fill, text on accent, hover and pressed states, data marks. Each use implies a lightness and a partner it must contrast with.
2. Choose lightness stops from those uses, not a fixed count: three or four may do for a badge, twelve for a design system. Spacing need not be even; space steps where distinctions are needed.
3. Choose a chroma envelope: as much as the gamut allows at each stop, a constant target reduced only where the gamut cannot hold it, a fraction of the maximum, or a hand-set list. A maximum-chroma bell is one choice, not a rule; quieter palettes keep chroma well below it.
4. Build with `scripts/palette_builder.py` (`mode: tonal`, in OkLCh lightness or HCT tone). It reports achieved chroma, where the gamut limited it, the deltaEOK between neighbours, and the WCAG and APCA contrast of the pairs you name.
5. Inspect step spacing by eye at delivered size; adjust stops where two neighbours look closer than their numbers say.
6. Validate the pairs that will actually be used, in every theme, including colours a transition passes through.

Radix-style semantic steps, Tailwind-style shades, Material HCT roles and relative OkLCh expressions (`oklch(from var(--brand) calc(l + 0.1) c h)`) are different constructions, not equivalent palettes; pick one and test its real pairs. Use the construction the host already uses (a Radix or Tailwind design system, a Material app, CSS relative colours in the codebase), since the roles must match the host's; with no host system, relative OkLCh expressions keep every step tied to one brand variable and are the easiest to move between themes.

## Match a Material host with HCT

When motion must sit inside an app that uses Material dynamic colour, derive colours the way the host does.

1. Find the host's seed colour and scheme variant (TonalSpot, Vibrant, Expressive, and so on) and which version of the colour spec it implements. The 2021 spec's TonalSpot uses fixed palette chromas and role tones; the 2025 spec changes chroma by light or dark mode and solves many tones from contrast targets.
2. Build with `palette_builder.py` (`mode: material`). The `material-2021` preset reproduces the 2021 TonalSpot scheme at standard contrast as material-color-utilities computes it; for other schemes or the 2025 spec, give the host's own palette constants and role table.
3. Inspect what was achieved: HCT lowers chroma that does not fit the gamut at a given tone, so a requested chroma is not a delivered one. Read the achieved hue, chroma and tone of each role and the contrast of each named pair, per mode. When a role's achieved chroma falls well short of the request, accept it, move the seed toward a hue that holds more chroma at that tone, or use the host's higher-chroma variant (Vibrant, Expressive); do not push chroma past what HCT delivers, because the host will not render it.
4. Keep exported role colours and animated states coherent with the host: a hover or press colour comes from the same roles, not from a hue rotation of the brand colour.

## Bind colours to roles, states and themes

Animate roles, not hex values. A role (primary text, accent fill, error, selected surface, focus ring, data series 3) resolves to a colour per theme, brand and state.

1. Name each role and the role it must contrast with; write the pairs.
2. Resolve every role per theme in a fixed inheritance order (base theme, then brand overrides, then density or campaign, then state), so a variant changes only the channels it means to change.
3. Check every pair that will render, in every theme and state, including the colours an animated transition passes through (`scripts/contrast_timeline.py`).
4. For a brand or theme variant, list the cues that must persist (identity colour, the order of emphasis, state meanings) and those allowed to change (layout density, timing, accent strength), then test the combinations that will actually ship. A constrained token set does not guarantee every pairing is coherent.
5. A script that emits the resolved colours (CSS from `palette_builder.py --css`) is the action; a list of token names is not.

## Choose colour for data

Pick the channel from the question before the colour: position on a common baseline or length for magnitude, an explicit whole for composition, ordered position for time, colour for category or state, edges for relationships. Colour is weak for magnitude when position is available, and two encodings layered on one mark must stay separable: test whether irrelevant variation in one channel slows reading of the other, and test conjunction searches as well as single-feature pop-out.

- **Categorical:** add colours one at a time. `palette_builder.py` `mode: categorical` keeps a candidate only if it stays at least `min_distance` deltaEOK from every kept colour under normal vision and simulated protan, deutan and tritan vision, and meets non-text contrast against the backgrounds; rejected colours say which pair failed. Run on the Okabe-Ito set against a dark surface it keeps six and rejects reddish purple against bluish green under deutan simulation. Give every category a non-colour identifier too (shape, label, position, pattern). Named palettes are candidates, not guarantees.
- **Sequential:** for ordered magnitude, lightness must change monotonically and evenly across the real data range; check neighbouring steps stay distinguishable under simulation and that no false boundary appears where the ramp's chroma kinks (`mode: scale`, `kind: sequential`). Look at spatial gradients and at values changing over time.
- **Diverging:** only when a meaningful reference (zero, target, mean) separates two directions. Put the reference at the centre colour, usually the lightest or darkest step; balance the arms in lightness and chroma; decide whether the range is symmetric around the reference or each arm is scaled to its own extreme, and say so in the legend (`kind: diverging`). A blue/orange pair alone is not a mapping.
- **Calendars and intensity fields:** declare the colour or intensity mapping and its scale, keep missing days visibly different from zero, show the interval, and keep cell positions stable as data updates.
- **Part-to-whole strips:** order and colour segments by the comparison they support, state the denominator and the treatment of rounding, small parts and missing categories.
- **Uncertainty bands:** say what the band is (confidence interval, prediction interval, observed spread), keep its opacity low enough that overlapping bands stay legible, and check that animating the band does not make the estimate look more certain or hide the interval.

## Hold a limited palette through quantised animation

When frames are quantised to a shared palette (GIF, indexed formats, low-colour displays):

1. Gather colours from representative frames of the whole sequence, including rare but important states (an error colour that appears for six frames). `scripts/colour_script.py extract` reports an area-weighted Oklab palette per beat and where named motif colours recur, which helps find what a palette must include.
2. Allocate entries where the eye is: smooth gradients, skin and brand colours need more steps than noisy texture.
3. Choose dithering by texture and temporal stability: off on flat colour, ordered or none where frame-to-frame shimmer would show, error diffusion only where it stays stable.
4. Decode the delivered animation and compare it with the source frames; a shared palette does not keep antialiased moving edges constant.

## Failure modes to catch

- An encoder's clip standing in for a gamut decision.
- A ramp that bands where mapped chroma kinks at the gamut edge.
- A palette with a fixed number of steps nobody needed, or untested real pairs.
- A Material-looking palette made by rotating hues instead of the host's scheme.
- Colour as the only cue for a category, or a diverging scale with no meaningful centre.
- Missing data drawn as zero.

## Completion checks

- [ ] Out-of-gamut colours were mapped by a chosen method, ramps inspected after mapping, and the encoded output checked.
- [ ] Palette stops come from uses, chroma from the gamut, and every used pair passes in every theme and transition.
- [ ] Host-matched colours use the host's scheme and its achieved chroma, tone and contrast were read.
- [ ] Data colours follow the question, survive colour-vision simulation and carry a second cue.
