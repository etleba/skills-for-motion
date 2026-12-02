# Localisation, Script and Accessibility

> **Load when:** language, script, direction, translation, captions, user text settings, reduced motion or alternate communication can change how kinetic type must be structured.

## Shape first, then choose animation units

Use the actual language, script, font, direction and shaping environment before deciding what moves independently. The visual result may contain contextual forms, ligatures, conjuncts, reordered marks, joining behaviour and glyph substitutions that do not correspond one-to-one with source characters.

Do not split text by code point and then ask the renderer to repair it. Preserve shaped clusters and permitted break points. If trustworthy shaping data is unavailable, animate a larger phrase, word or line unit instead of inventing glyph boundaries.

Verify materially different scripts with a competent reader. Font cmap coverage or a successful render only proves that something was encoded or drawn; it does not prove correct shaping, language conventions or reading.

## Build direction from meaning, not blanket mirroring

Treat paragraph direction, inline direction and spatial motion as related but distinct. In mixed-direction content, numerals, Latin names, punctuation, icons and brand marks may need different handling inside one text system.

- use logical start/end relationships rather than hard-coded left/right where the meaning follows reading direction;
- retain physical or conventional direction where mirroring would change the meaning;
- test mixed-direction strings, punctuation and changing numbers together;
- treat vertical writing as a different composition and motion problem rather than rotated horizontal type.

## Localise semantic events, not English indices

Record the meaning of cue points such as emphasis, interruption, reveal, comparison or recovery separately from character positions. A translated phrase can then assign its own words, clusters and timing to the same semantic event.

Recompose translated text rather than fitting it back into English geometry. Reconsider line breaks, measure, scale, alignment, entrance direction, animation unit and stable hold. Independently retime the translated phrase from its actual reading and speech emphasis.

Test expansion and contraction, not only one long-language example. Include names, punctuation, units, dates, quantities and locale-formatted numerals because they can change both width and directionality.

## Use pseudolocalisation as an early stress test

Run `../scripts/pseudolocalise.py` on real production strings before translations are available. Use it to expose fixed-width assumptions, clipping, placeholder handling, expansion and directional-container problems.

Pseudolocalisation is deliberately synthetic. It does not validate translation, script shaping, culture, font fallback or real reading. After it finds structural weaknesses, repeat the design test with actual translated copy and relevant language users.

When actual font files are available, `../scripts/font_probe.py` can inspect encoded glyph coverage. Missing codepoints are useful evidence; complete cmap coverage is still not shaping proof.

## Preserve access when motion is reduced or interrupted

Essential wording, state and order must remain available when displacement, rapid scale, continuous motion or animation playback is reduced. A reduced variant should preserve the communication hierarchy, not merely slow every transition.

Where the host supports it, allow pause/stop or stable states for moving text that otherwise obstructs reading. Preserve enough duration control for the audience to finish the required reading rather than forcing a fixed animated pace. For presentation builds, make each step something the presenter can hold while speaking, order the builds with the explanation, step through the real advance sequence on the display it will be shown on, and keep a static version that reads complete where the build cannot play. For an explanatory sequence, divide it into segments the viewer can pause, replay or step, cue the change that matters in each, align narration or captions with the exact event they explain, and give a static or transcript path.

## Keep captions and equivalent text independent of expressive type

When expressive typography carries dialogue, lyrics or sound-derived meaning, provide faithful captions or a transcript where that information must be accessible. Do not assume an animated interpretation is a faithful transcription.

Treat picture, title typography and captions as separate reading tasks. If they compete for the same interval or region, quiet, move or retime the expressive layer before compromising the informational caption.

For live text, preserve a semantic DOM/accessibility representation where the platform provides one. For rendered video or image output, provide an appropriate text alternative or adjacent transcript describing the essential subject, action and result when the motion itself carries information.

`../scripts/caption_timing_lint.py` can inspect authored caption intervals, exposure limits, gaps and concurrency. `../scripts/reading_timing.py` reports aggregate exposure rates only. Neither establishes comprehension or accessibility by itself.

## Stress user and host typography changes

Where users or the platform can alter text appearance, exercise the actual supported conditions: font scaling, spacing overrides, fallback fonts, bold/increased-contrast preferences, forced colours, zoom and high-contrast states.

Recompute layout after those changes. Do not shrink the user-requested text merely to preserve the original composition. Check clipping, overlap, focus/access order, line breaks, figure-ground boundaries and every animated state affected by reflow. Under forced colours the system replaces the author's colours at paint time and shadows or background effects can disappear: give text a boundary against its surface using the system colour roles (for example CanvasText and Canvas in CSS), keep focus and selected states distinguishable, and keep any meaning that colour alone carried; an author-designed high-contrast theme is a separate mechanism and needs its own check. Where the host inverts or recolours the page (full or partial inversion, dark-mode filters, themed sections), view the delivered asset in each supported context: transparent mattes and fringes can show, embedded images may be inverted or left alone, and text may land on a colour you did not design for; correct the asset or the applied colour roles and check the final rendered state again.

Use `../scripts/type_box_audit.py` for measured frame/safe-region containment after reflow. Visual balance, contrast criteria and reading still require the appropriate human or platform-specific review. Contrast is measured on the delivered pixels: take the text colour and the colour behind it at the worst frame, name the criterion (a WCAG 2 contrast ratio, or APCA, which is polarity-sensitive and depends on text size and weight), measure again after compositing, transparency and encoding, and when a pair or an interval fails change the text colour, add a supporting surface or change the state that is readable then. A figure is evidence for the pair measured, not a pass for the shot. Report an APCA value as a signed APCA result with its version and a WCAG figure as a ratio; they are different scales and do not convert into each other. No script here calculates contrast, so record that in the project's notes.

## Test cultural and perceptual assumptions locally

Motion direction, fragmentation, colour, symbols, spatial metaphors and emphatic forms can have learned meanings. When the treatment depends on those associations, compare it with the target audience rather than treating a familiar convention as universal.

Separate visibility from comprehension. A word can be technically present yet crowded, confused, low-contrast or too brief to identify. Test the actual task with and without competing animated layers, then reduce the interfering cue before simply making the target louder. To compare two hierarchy variants, change one thing between them, assign people to the variants at random, hold content and exposure the same, give everyone the same task, and measure task success, errors and time rather than preference or clicks alone; with few participants treat a difference as a lead to repeat, not a result.

## Completion

The localisation/access path is ready when text is shaped before segmentation; semantic cue points can migrate to a translated phrase; line breaks, direction and timing are recomposed rather than inherited from English; pseudolocalisation is followed by real-language testing; user/host text changes do not silently break the motion; and essential information remains available through stable, reduced, captioned or textual forms as appropriate.

For animation-unit mechanics, continue with `glyph-word-line-choreography.md`. For reading windows and caption timing, use `temporal-reading-and-cue-timing.md`. For renderer/font-resource questions, use `type-production-render-and-delivery.md`.
