# Interface Text, Icons and Localisation

> **Load when:** the text in a live interface changes, animates, scales or is translated; choosing and testing faces, sizes and number formats for interface use; checking fonts and their licences; or choosing, constructing and animating the icons and symbols that mark controls and states.

Text and symbols are the parts of an interface that people read. Motion changes what they have to read and when, so test them in motion, at real size, with real content.

## 1. Stress the type before trusting it

Test with realistic extremes, not a short placeholder: long and short strings, punctuation, numerals, several languages and scripts, the real display sizes and the real durations. A short placeholder hides every failure. Define the responsive changes (wrapping, truncation, size steps) that handle the extremes, and keep the text readable in every animated state.

**Choose a face from a specimen made for its job**, at the real size, distance, exposure and rendering conditions. Compare apertures, counters, stroke survival, width, the distinction between ascenders and descenders and the confusable glyphs (I, l and 1; 0 and O), using the actual language and numerals.

**Choose the optical size for the rendered size.** At small sizes, apertures, spacing, stem weight and joins need to be more open and heavier. If the font lacks a suitable axis, use an appropriate static optical master or compensate, and proof the affected features.

**Build the type scale from a base and a ratio,** then assign real content roles and tune by hand (sizes, weight, spacing) where a geometric progression fails. Compare adjacent roles in use, and give them distinct emphasis without forcing every role into a different size.

**Set a readable block by adjusting measure, leading, alignment and paragraph separation together.** Test return sweeps, phrase continuity and real reading comfort. Choose ragged, justified, centred or indented settings by language and content, not by a fixed character count.

**Choose case by the reading task.** Capitals suit a brief identification at a glance; sustained reading is slower in them. Test the actual words at the intended exposure.

## 2. Align text from its ink and map faces to resources

Text sits in a line box that is taller than its ink. To align to the visible glyphs, use the font's cap height, baseline, ascenders, descenders and leading, trim or compensate the unused space where the platform supports it, and test real strings and fallback fonts without clipping accents or descenders.

Map each requested face, style and weight to the actual font resource (or variable-axis range), and check which font and metrics the renderer used. Look for missing glyphs, substituted weights and metric differences between platforms; supply the right resource or adjust the layout on purpose.

Check that the delivery is allowed by the font's licence: rendered output, an editable project, a reusable template, web or app embedding and server rendering are different uses. Choose a compatible resource or a different delivery form where the licence does not cover the one you need.

## 3. Variable fonts, scaling and reflow

Inspect the font's real axis ranges and metrics, build specimens at the extremes and in between, and animate one axis at a time before combining them. Weight, width, optical size, slant, italic and custom axes serve different purposes; correct reflow and glyph failures as they appear. Animating weight or width changes the line's length, so reserve space or use a measure that does not move neighbours.

Exercise user font scaling and spacing overrides, and check reflow, clipping, overlap, access and focus in every animated state. Recompute geometry and keep reading order and interaction intact; do not shrink the text to protect the composition.

## 4. Shape scripts before choosing animated units

Shape text with the correct script and language behaviour before deciding what to animate. Preserve context-dependent forms, joins, marks, reordering and permitted break points; use clusters that follow the shaped result, never characters, and verify with a competent native reader. Animating by letter works for scripts that connect by position only when the shaping is kept.

Test whole animated text units across durations and interpolations, telling apart full reading, glancing, recognition and texture. Include entry and exit competition, silent viewing and realistic devices.

## 5. Numbers, locale and translation

- **Changing numbers.** Choose tabular or proportional figures for the task, align decimals and signs, keep units readable, and reserve a stable measure so neighbours do not jump as digits change. Tabular figures are usually right for counters and tables.
- **Locale.** Format dates, times, quantities, currencies and numeral systems for the actual locale while keeping the underlying value separate. Inspect reflow, digit widths, separators and mixed-direction runs as values change.
- **Pseudolocalise before translating.** Replace real strings with expanded, accented or non-Latin test strings to expose clipping, hard-coded text, expansion, script and fallback problems and direction problems; then retest with real translations and the people who read them. Direction, in layout and movement, is covered in `responsive-motion-components.md`.

## 6. Choose the symbol and test it

Choose a symbol by the distance between what it shows and what it means, allowing for familiarity, concreteness, detail and context. When meaning is ambiguous, compare symbol only, text only and symbol with a label. Choose among icon, illustration, photograph, diagram and text from the recognition, explanation, specificity and emotional role needed at the available size and time.

Test a symbol with open-ended interpretation before telling people the answer, then in its real task. Separate three things: seeing the depicted object, understanding the intended meaning, and choosing the right action. Revise the metaphor, or add a label, when they diverge.

Check small-size recognition: the target must survive a small output, reduced contrast, a colour-vision simulation and reduced detail. Replace hue-only distinctions with shape, value, spacing or timing, and retest the task. Compare an icon alone and among its neighbours for crowding (see `targets-reach-and-focus.md`).

Find and reuse symbols by their depicted form and by their intended use, and inspect whether a match's context is right instead of trusting a file name or keyword; tell a multipurpose form from a specialised semantic symbol.

## 7. Build symbols as a family

- **Common frame.** Establish shared bounds, keylines and several reference shapes (filled, open, round, pointed, asymmetric). Correct apparent size and weight first, then optical position; check each member against all references at actual size and in each state.
- **Strokes and corners.** Choose caps, joins and miter limits on purpose, inspect acute angles, and compare live strokes with expanded outlines in the actual renderer; keep an editable master when delivering expanded outlines.
- **Polarity.** Compare dark on light and light on dark for apparent weight, counter openness and edge spread, and make a separately adjusted reverse form when inversion changes the read.
- **Filled or outlined.** Decide per symbol, size, polarity and state, keeping the diagnostic outer or inner features, and choose a state contrast that stays understandable through the transition.
- **Variable icon axes.** Drive fill, weight, grade and optical size by state or emphasis, and test the whole interpolation for shape loss, metric drift and polarity changes.
- **Custom symbols in a platform font.** Build from the target system's own template and the masters it requires, interpolate and export, and inspect the requested weights and scales against the host's metrics.
- **Symbol with a state modifier.** Build a semantic symbol from a recognisable base and a distinct modifier; balance the modifier's position, overlap, separation and apparent weight at each needed size and keep the base's contour recognisable.
- **Size-specific drawings.** Where scaling loses recognition, draw a simplified version for the small size.

## 8. Derive motion from the subject

A symbol or brand moment described only by adjectives ("friendly", "snappy") has no motion yet. Derive reusable behaviour from the subject's characteristic actions: say concretely what moves, in what relation, under what conditions, and how it enters, sustains and exits. Then check it in the component and at the sizes it ships at.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Layout breaks with a long translation | Tested on a short string | Pseudolocalise early |
| Text jumps as digits change | Proportional figures, no reserved measure | Tabular figures and a stable width |
| Accents or descenders are clipped | Aligned to the line box | Align from the ink; test fallbacks |
| Animated Arabic or Indic text falls apart | Split into characters | Shape first, animate clusters |
| Wrong font in production | Requested face not mapped | Check which font rendered |
| Icon reads differently in dark mode | Polarity not adjusted | Make a reverse form |
| People pick the wrong action from an icon | Meaning not tested | Test open-ended, then in task |

## Completion checks

- [ ] Type was tested with extremes, languages and real sizes, and with user font scaling in every animated state.
- [ ] Faces map to the resources that render, and the delivery fits their licences.
- [ ] Scripts are shaped before units are chosen; numbers use a stable measure; locale formats and pseudolocalisation were tested.
- [ ] Symbols were tested for meaning, in task and at small size, with a non-colour cue.
- [ ] The symbol family shares a frame, with polarity and size variants.
- [ ] Motion for a symbol or brand moment comes from the subject's concrete actions.
