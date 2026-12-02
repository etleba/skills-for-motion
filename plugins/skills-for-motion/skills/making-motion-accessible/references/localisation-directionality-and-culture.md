# Localisation, Directionality and Culture

> **Load when:** motion, text or symbols will be seen in other languages, scripts, reading directions or cultures; when right-to-left layouts, translated copy, locale formats, shaped scripts, borrowed symbols or metaphors, or gestures with learned meanings are involved.

## Direction is not one thing

Reading direction, navigation direction, timeline direction, physical-world direction and symbolic direction are different, and each decides separately whether it mirrors. Build motion from logical directions (start and end, not left and right) and list the exceptions where direction carries meaning that must not flip: clocks and dials, media controls and timelines, maps, numerals, logos, physical or spatial truth, and gestures with an established orientation. Do not solve localisation with a global horizontal flip, and do not reflect a finished video.

For an authored motion spec, `scripts/inclusive_motion_builder.py directionality --input motion.json --direction rtl --width 1280 --output mirrored.json` makes the mirrored version, taking the spec's `authored_direction` (default `ltr`) as the starting point:

- anchor positions (`x`, `left`, camera x) mirror about the canvas, with `element_width` on a track when its value is a left edge rather than a centre;
- offsets and skews (`translateX`, parallax x) negate;
- rotations flip only where the track is marked `semantic_direction` (a turning arrow), not for a spinner;
- a track with `mirror: false` keeps its orientation (a clock hand, a play control);
- tracks carrying a `stagger` run in reading order, so a list that cascades from the first item in English cascades from the first item at the right in Arabic or Hebrew.

It writes only to `--output` and refuses to replace a file without `--force`. Then test the real behaviours, not the numbers: back and forward, progress bars, carousels, panel entry and exit, navigation state and directional symbols all have to agree with each other, and mixed-direction content (an Arabic sentence with a Latin name and digits) has to keep its order.

## Shape the script before animating it

Shape the text with the right script and language behaviour before choosing an animated unit. Keep context-dependent forms, joins, combining marks, reordering and permitted line breaks, and animate in clusters that respect the shaped result. Animating code points one by one breaks Arabic joins, Indic sequences, bidirectional order and vertical writing, and independent per-character drawing also breaks kerning and ligatures in Latin. Use semantic cue identifiers for timed reveals, not English character positions. Verify with a competent native reader; character counts are not widths.

## Translation changes the timing

- Recompose translated phrases and retime reading and speech emphasis independently: expansion and contraction, line count, script-appropriate line breaks, containers and direction, numerals, names and punctuation. Do not shrink a translation into the English layout and edit.
- Reserve spatial and timing room so translated copy neither collides with a motion path nor disappears before it can be read. Recompute each text item's stable window with `scripts/caption_text_timing.py text items.json` using the translated length, and check translated caption tracks with `caption_text_timing.py captions` when speech phrases change length.
- **Stress early.** Test realistic extremes (longest words, punctuation, numerals, other scripts, display sizes and durations) and define the responsive change for each. A short English placeholder hides failure.
- **Pseudolocalise** real strings before translation (expanded length, accented and combining characters, a right-to-left pass, brackets that show truncation) to expose clipping, hard-coded text, expansion, script fallback and direction problems. Then test with real translated content and with people who read the language. Pseudolocalisation cannot certify a translation or how an audience reads it.
- **Formats.** Format dates, times, quantities, currencies and numeral systems for the locale (which is more specific than a country), keep the underlying values separate, and look at reflow, digit widths, separators and mixed-direction runs as values change.

## Culture is context, not a preset

Direction, colour, gestures, personification, symbols, speed and spatial hierarchy can carry learned meanings. A borrowed formal or symbolic relationship has to be tested against its cultural context and intended audience, separating what is perceptually structural from what is learned. Practical consequences:

- Compare designs with relevant participants, including the variation within an audience, instead of inferring a viewer from a nationality. Nationality is not a stand-in for language, platform familiarity, task or circumstances, and it does not tell you technical familiarity.
- Separate three things that are easy to blur: script and direction requirements, conventions learned from the platforms people actually use, and aesthetic preference.
- Cultural frameworks can prompt questions about what to adapt; they do not predict an individual or justify a national style preset. Summaries of regional preferences are hypotheses to test.
- Use local review for high-stakes metaphors and gestures. Preserve brand identity at the level of principles and allow necessary layout, timing and symbol variants; consistency does not mean pixel-identical.
- Keep the operation observable: what was shown to whom, what they understood and did, what changed. A cultural check is a test with people, not a separate approval process.

## Symbols and their meaning

A recognisable drawing can still communicate the wrong action or idea. Choose a symbol by the distance between what it shows and what it must mean, allowing for familiarity, concreteness, detail and context. When meaning is ambiguous compare symbol only, text only and symbol with label. Test interpretation open-ended before revealing the answer, then in the real task, and keep three questions apart: can they see the depicted object, do they understand the intended meaning, and do they choose the right action. Revise the metaphor or add a label when they diverge. A logo reveal or icon morph needs the intended interpretation at its end, not just visible pixels, and a single published acceptance figure is not a universal release criterion.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| everything mirrored, including the clock | global flip | mirror by meaning; keep `mirror: false` |
| Arabic text breaks while animating | per-code-point units | shape first, animate clusters |
| translated line vanishes before it is read | English timing kept | recompute the stable window |
| date reads as another date | wrong locale | format per locale from the value |
| a gesture offends or confuses | assumed universal | local review; offer an alternative |
| icon read as the opposite action | symbol meaning assumed | open-ended test, then in task |

## Completion checks

- [ ] Mirror and non-mirror decisions are explicit and follow meaning, and were tried in the real layout.
- [ ] Representative scripts and locales were tested with real shaping; translated timing and layout were recomputed.
- [ ] Cultural and symbol interpretation was tested with relevant people or marked NOT RUN.
- [ ] Reduced-motion and accessibility paths were checked in the localised versions as well.
