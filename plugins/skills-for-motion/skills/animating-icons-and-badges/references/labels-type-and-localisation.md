# Labels, Type and Localisation

> **Load when:** choosing and setting the text in a badge or micro-widget: typeface, size, case, figures, fitting and measuring text, fonts in image embeds, animating text, right-to-left and translated labels, numbers, dates and user font scaling

In a badge the text is usually the content. It must read at 11 px, survive the viewer's fonts, and keep its width when values change.

## Give type one clear job

Decide what the text does before styling it: the value to be read exactly, the label to be recognised at a glance, or a qualifier read only when needed. Compose the badge around the dominant one. Type laid over an icon, embedded in a shape, interlocked with a mark or transforming into it each needs its own separation and alignment; decide which relationship it is and keep it consistent.

## Pick a face for 11 px

Choose with a real specimen at real size, on the real background:

- open apertures and counters (c, e, s, 6, 9 stay open), generous x-height, sturdy stems;
- unambiguous I, l, 1 and 0, O; check the actual words and numbers, not only a pangram;
- an optical size or a static small-size master made for this size when the family offers one; display cuts close up at 11 px;
- hinting or good rendering on the target platforms; check Windows and macOS rendering, which differ.

Pair faces only when there are two jobs (a label face and a numeral face). Choose one anchor face, and make the second one clearly different in role, or use two styles of one family; a near-match reads as a mistake.

Size roles from a scale, then hand-tune: label and value often share a size and differ by weight or colour. Do not force every role to a different size in a 20 px badge.

Use case by task. Short all-caps labels can be recognised at a glance (BUILD), but sentence case reads faster for anything longer and translates better. Test the real words at the real exposure.

## Fix the numbers

- Use tabular (fixed-width) figures for any value that changes (counts, percentages, versions in a ticker), so digits do not shuffle and the badge does not change width as the number updates.
- Reserve the width of the widest expected value (`micro_layout_lab.py text-fit` with several strings reports the stable measure), align on the decimal point or the right edge, and keep the unit readable.
- Format numbers, dates, times and currencies for the reader's locale (1,234.5 or 1.234,5; 05/10 means different days) while keeping the underlying value separate from its display. Check digit widths, separators and mixed-direction runs.

## Measure text, and plan for the viewer's fonts

An SVG shown as an image renders `<text>` with the fonts on the viewer's machine: external web fonts do not load. So:

- measure the label and value in the font you expect (`micro_layout_lab.py text-fit --font file.ttf`, or `compact_motion_builder.py badge --font file.ttf`), and pad for the difference;
- list a fallback stack ending in a generic family (`Verdana, DejaVu Sans, sans-serif`); `badge_svg_lint.py` warns when there is none;
- pin the drawn width with `textLength` and `lengthAdjust` so a wider fallback font is squeezed to the measured width instead of overflowing the badge;
- convert text to outlines when the exact face matters more than selectable text, and keep the live-text master.

Align from visible ink, not the line box: cap height and baseline set the vertical centre of a label in a badge; descenders (g, p, y) and accents must not clip. Let round letters and punctuation overhang the alignment edge slightly where a column of badges or labels should look straight.

Check that the font's licence allows the delivery: embedding a subset in an SVG, serving it on the web or rendering it into images are different permissions. Map each requested weight and style to the actual font file used, and confirm in the browser which font rendered (missing glyphs and substituted weights change the width).

## Custom glyphs and symbol fonts

When the badge needs a custom symbol inside text (a status glyph in an icon font, a custom emoji), build it from the target system's template and masters, export the weights and scales required, and check it against the host font's metrics at size: baseline, advance width and how it sits next to letters.

## Animate text as text

- Keep words readable during motion: a badge value is read in a glance, so it must be fully formed and still for most of its exposure. Animated text units can be read fully, glanced at, recognised by shape or become texture; decide which each unit must be, and test the whole sequence at real speed, without sound and on a real device.
- Animate the relationship that matters (old value giving way to new, a word arriving) rather than every letter.
- Plan when a word becomes readable and when attention moves on. If letters scramble or morph, set where readability returns and keep supporting text so the meaning is not lost meanwhile.
- Keep the features that identify each glyph (counters, joins, terminals) through morphs, rotations and deformations; when an outline morph cannot stay readable, cut or cross-fade instead.
- Watch letter spacing during scale, blur or weight changes; adjust at intermediate states so letters do not collide or open holes.
- Variable fonts: read the font's real axis ranges, build specimens at the extremes and in between, animate one axis at a time and then combinations, and fix reflow. Width and weight axes change the text's width: reserve it.

## Shape and direct text correctly

- Shape text with the script's rules before choosing animated units: Arabic joins, Indic reordering and marks, and emoji sequences make "one letter at a time" wrong. Animate by grapheme cluster or by word, and have a fluent reader check the result.
- Build layout and motion from logical directions (start and end), not left and right. In a right-to-left language the label sits on the right and progress fills from the right, but a media-playback arrow or a clock keeps its physical direction. Test mixed-direction strings such as a Hebrew label with a version number.

## Prepare for translation and scaling

- Pseudo-localise real strings before translation (longer, accented, bracketed) to expose clipping, hard-coded text and direction problems; then test with real translations and native readers.
- Translated labels can be much longer: let the badge grow, abbreviate deliberately, or move the label to alt text. Re-time any text motion for the new length and reading order.
- Stress the system with realistic extremes: long version strings, "unavailable", large counts, punctuation, numerals, every language and every display size.
- In micro-widgets, exercise user font scaling and text-spacing overrides in every animated state: text must reflow without clipping, overlap or lost focus. Recompute the layout rather than shrinking the text back down.

## Set short blocks well

When a micro-widget carries a sentence or two (a tooltip, a status message), set measure, leading and alignment together, keep phrases intact across line breaks, and test the real reading rather than a character count.

## Failure modes to catch

- Proportional figures in a changing value, so the badge jitters in width.
- Text that overflows when the viewer's font is wider; a font stack with no generic fallback.
- Descenders or accents clipped by a tight badge.
- Letter-by-letter animation that breaks shaped scripts.
- Left and right hard-coded in a layout that will be mirrored.
- A font used outside its licence.

## Completion checks

- [ ] The face was chosen from a real specimen at size; figures are tabular where values change.
- [ ] Text was measured in the expected font, has a fallback stack and a pinned width.
- [ ] Animated text is readable at real speed and keeps glyph identity.
- [ ] Shaping, direction, translation length, locale formats and font scaling were tested.
