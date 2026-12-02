# Themes, Polarity and Colour Roles

> **Load when:** you are building brand or theme variants (light, dark, seasonal, partner, density, platform), binding colours or motion parameters to roles, migrating parameters to a new mapping, making a reverse form, deriving a tonal palette for a mark, or checking how a host's display transformation changes the asset.

A variant changes what the brief says it changes and nothing else. The recognition cues and the behaviour that carry the identity persist; the rest may move.

## 1. A variant is an operation, not a reskin

Define the variant by:

1. **Channels it changes.** Colour, type, shape detail, timing, layout, density. Name them.
2. **Resolution order.** Where a value is inherited, resolve it in a known order (base, brand, mode, density, platform), so the same inputs always give the same result.
3. **What must persist.** The recognition cues (silhouette, order, rhythm) and the interaction meaning.
4. **What may change with context.** A different layout or timing is allowed where the direction requires it; a brand's identity can include timing, interaction and spatial composition, not only palette.

Test the combinations you will deliver (brand by mode by density by platform) and the transitions between states, not every possible combination. A constrained set of values still needs proof at the combination level, and arbitrary pairings are not guaranteed coherent. Do not manufacture unused themes.

## 2. Bind parameters to roles

Bind reusable motion and appearance parameters to the role they play (emphasis, background, feedback, surface) and the component that uses them, keeping the underlying values and units inspectable. A name such as "emphasis" does not specify the movement: its trigger, property, duration, easing and limits must stay explicit. Resolve the chosen context and diagnose missing, cyclic, mismatched or unintended bindings. Add indirection only where it enables a real variation.

Colour roles: bind each colour to a meaningful foreground and background pair, state or emphasis role so a palette change preserves the intended relation. Resolve the bindings to the actual render values and check every state and theme pair you use, including interpolated transitions between them.

To move to a new mapping, transform the existing parameter uses while keeping a reversible source, identify the cases that need a real behavioural or structural change rather than a value swap, and compare rendered states before accepting the replacements.

## 3. Tonal palettes for a mark

Build the palette from the required uses and lightness stops, adjust the chroma envelope to the actual gamut limits and the intended accent strength, inspect the perceptual spacing of the steps, and validate the foreground and background pairs the palette will really use. Check them with `scripts/mark_size_ladder.py ladder MARK.svg --outdir out`: the `colour` section lists each part's colour, the contrast of each against white and black (graphical objects need 3:1; text needs more), and the pairs of parts that become hard to tell apart under simulated protan, deutan and tritan vision. Separate confusable parts by value, shape or position, not hue alone.

## 4. Polarity

Dark on light and light on dark are not the same drawing. Light shapes on dark backgrounds appear to spread, which can fill counters and make strokes look heavier; and the combination of an outline drawing with reversed contrast at a small size is the worst for recognition. Compare the versions: `scripts/mark_size_ladder.py polarity MARK.svg --sizes 16,24,32,48 --reverse-delta 0.15 --outdir out` shows dark on light, light on dark as drawn, and light on dark with weight reduced. Where inversion changes the read (apparent weight, counter openness, edge spread), draw a separate reverse form with adjusted weight and counters, and keep both as masters. Where a variable font supports a grade or weight axis, use it for the reverse version instead of redrawing.

Design light and dark arrangements separately around the same hierarchy rather than inverting one; check that the inversion does not move the identity cues.

## 5. What the host does to the asset

Hosts transform colour. Inspect the delivered asset in each supported context: full or partial client inversion, forced-colour modes, exposed mattes and halos, embedded imagery, and themed sections inside a page. Render the final state in each, correct the asset (a stroke or matte that survives inversion, a transparent background, separate light and dark files) or the applied roles, and retest. A brand colour and an error state can collide even where each is familiar alone; text or shape must preserve the distinction without a supposedly neutral hue.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A reskin that lost the identity | persisting cues not named | list the cues, then rebuild the variant |
| A variant resolves differently in different places | no resolution order | state the order and resolve once |
| Dark version looks heavy and clogged | same drawing reversed | use the polarity sheet and a reverse master |
| Two parts merge for some viewers | hue-only distinction | add value or shape |
| The logo vanishes in a host's dark mode | inversion not tested | test the delivered state per host |

## Completion checks

- [ ] The variant names its channels, resolution order, persistent cues and allowed context changes.
- [ ] Delivered combinations and their transitions were tested.
- [ ] Bindings resolve to real values with units; no missing or cyclic binding remains.
- [ ] Reverse forms exist where inversion changes the read; host behaviour was inspected.
