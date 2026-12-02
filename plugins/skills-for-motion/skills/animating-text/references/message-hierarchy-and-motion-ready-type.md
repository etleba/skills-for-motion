# Message Hierarchy and Motion-Ready Type

> **Load when:** choosing typefaces, pairing roles, building hierarchy or scale, aligning visible glyphs, handling numeric copy, or stress-testing the static type system before animation.

## 1. Establish the reading contract

For every text element, state the required outcome before choosing motion:

- **full-reading:** wording and order must be understood;
- **glance:** a short label, value or state must be acquired rapidly;
- **recognition:** identity or a familiar word shape is enough;
- **texture-transition:** texture, asemic form or transition; reading is deliberately secondary.

Rank primary, secondary, tertiary and ambient copy by meaning, not by intended animation amplitude. The static composition must already expose that hierarchy through role, size, weight, position, spacing, contrast and isolation. Build it by simplification: reduce the frame to binary masses of dark and light, then to grouped values, then set the actual type, and go on only while the intended first, second and third reads survive each step; if one does not, fix the hierarchy there before adding colour, finish or motion. Judge it again stripped of finish (no texture, glow, outline or shadow): if a block of type is still one undivided mass, add real structure first (line breaks, grouping, a step in scale or weight, space) and then restore the finish.

Use real copy as early as possible. Build a stress set containing the shortest and longest plausible strings, punctuation, mixed case, numerals, signs, units, names, fallback characters and the languages/scripts that the deliverable actually supports. A system that only works for the elegant sample is not a system.

For each consequential text element, map five coupled roles before animation: **semantic** (what must be understood), **graphic** (how it carries hierarchy or image structure), **temporal** (when it arrives, stabilises and releases attention), **construction** (live text, shaped runs, outlines or raster), and **delivery** (editable project, rendered output, web/app, template or other host). Changing one role can force another to change: outlining may break localisation, a subtitle role may require a quieter image relation, and a delivery host may remove the feature or font the hierarchy depends on. Compose type and image around the dominant communication event rather than treating type as a pasted-on layer. When the brief gives a still target (a style frame or mock-up), take it apart before approving it: list the layers the type depends on (text, masks, image, background) and what binds them (alignment, overlap, depth order), then make a timed study of the hardest move between two of its states, because a still can hide a transition that cannot be built.

## 2. Select a typeface by the actual role

Do not choose a face from classification alone. Test candidate fonts at the real size, distance, background, exposure and renderer. For each required role inspect:

- character differentiation, especially confusable forms such as `I/l/1`, `O/0` and open/closed counters;
- x-height, cap height, ascenders, descenders, apertures and stroke contrast;
- width and texture across the real strings;
- available weights, widths, optical sizes and other variation axes;
- glyph coverage and fallback behaviour for required scripts and symbols;
- rendering at the smallest and fastest required condition.

Treat research-derived proportions or platform defaults as candidate starting points unless the target specification actually requires them. A large x-height, low contrast, sans-serif classification or nominal weight does not prove legibility. Compare the concrete faces in the target context.

Use `scripts/font_probe.py` when an actual OpenType font file is available. It can report names, metrics, encoded glyph coverage, registered variation axes, OpenType feature tags and OS/2 embedding bits. Those observations narrow the choice; they do not replace a rendered specimen or the font licence.

## 3. Pair typefaces by role and structural relation

First ask whether a second face is necessary. A single family or superfamily is often enough when hierarchy can be carried by size, weight, width, optical size or style.

When two faces serve distinct jobs:

1. choose an **anchor face** for the more constrained role;
2. compare the second face at the same real strings and sizes;
3. inspect structural agreements such as x-height, cap proportion, width, rhythm and terminal character;
4. inspect intentional contrast in classification, texture, stroke modulation or voice;
5. reject pairs that are too similar to create a useful distinction yet different enough to look accidental;
6. animate the pair together before approval, because changing weight, width or scale can alter the relationship through time.

Do not use a memorised pairing list as evidence. A pairing is successful when its two roles remain distinct and coherent under the actual hierarchy and motion.

When a very large font library has real co-usage data, a typeface-usage network or nonnegative matrix factorisation can be used to surface structural groups and pairing candidates. That is candidate discovery only: usage frequency does not prove visual compatibility, role fit or motion performance. This Skill does not bundle that modelling algorithm, so use it only when a trustworthy implementation and dataset already exist, then apply the specimen test above to every retained candidate.

## 4. Build a scale, then choose the roles from it

A geometric ratio can generate candidate sizes, but it is not a typographic law. Use `scripts/type_scale.py` to create an inspectable starting ladder from a base size and ratio, then choose each role's value from the ladder according to content, available space, optical size, viewing distance and hierarchy; if a role needs a value the ladder does not give, rerun with another base, ratio or `--round-to`, or record in the project's notes that it was set by hand because no script provides it. Pass `--base` and `--ratio` from the project: if either is left out the script silently uses 16.0 and 1.2, and `--steps-down` and `--steps-up` also default to 1 and 4; these are placeholders in caller-defined units, not recommendations.

A useful scale record names the roles rather than merely storing numbers. Include display/title, headline, body, label/caption, numeric/data and any micro or environmental role that behaves differently. When roles are handed to a host as named tokens or custom properties, name each by its role, keep its unit with its value, and render every role in the real component to confirm that it resolves to the intended value; add a layer of indirection (a token that points to another token) only where two themes or states need different values for the same role. When an existing scale or axis mapping is replaced, keep the old values in the record, map each role from old to new in a written table, list the roles that need a different structure and not just a different number, and compare rendered states before accepting the change.

Test adjacent roles in the same composition. If two nominal sizes do not create a reliable hierarchy, change the combined role treatment rather than forcing a preferred ratio. Promote or demote a role in motion only when its rank, its distance in the scene or its state really changes, and let a demoted item settle at the lower role's size and weight; constant zooming on a role that has not changed rank blurs relative importance. Size, weight, case, width, colour, spacing and temporal exposure can share the hierarchy job. When size or weight stands for a data value, state the mapping (proportional, or labelled steps), keep one baseline for comparing sizes, show the number where exactness matters, and do not also encode the same value in colour and motion unless each carries a separate meaning that a viewer can tell apart.

## 5. Separate line metrics from visible ink

A renderer lays out font metrics; the viewer sees glyphs. Do not assume the line box, advance box or geometric centre is the visible edge of the text.

For compact labels, badges, titles and centred lockups inspect:

- baseline, cap height, x-height, ascender, descender and line gap;
- actual ink bounds of the strings that matter;
- fallback-font metrics under the same container;
- clipping risk for diacritics, punctuation and script-specific marks;
- whether an optical offset is still needed after metric trimming or text-box controls are applied.

Do not apply a generic upward offset on top of a renderer or font correction that already solved the metric problem. Metric correction and optical correction are different operations. Prefer the renderer's own text-box trim where the target supports it and its fallback fonts report metrics the same way; use measured offsets from the ink bounds of the real strings (including accents and descenders) when the target lacks that control or the fallbacks differ, and measure again after either so no mark clips. To see a size or baseline difference between two suspect forms, alternate them in the same place at the same size, in either order and in both polarities, and note what jumps (height, weight or position) before correcting that property.

### Overshoot

Professional typefaces commonly let round and pointed forms extend beyond flat reference lines so they appear equal in size. When evaluating or drawing lettering, compare round, pointed and flat forms on common baselines and cap/x-height references. Adjust only when the actual specimen looks short, floating or uneven. Overshoot is not one constant: set it per form (pointed forms usually extend further than round ones) and check it again at each weight, at the smallest and largest delivered sizes and in reverse polarity, because the amount that looked equal in one can look short or heavy in another. Judge it by laying round, pointed and flat forms against the common reference lines at the delivered size and correcting until none looks short or floating, and keep one rule across the weights of a family.

Do not enlarge every `O`, `A` or `V` in an existing font. The typeface may already contain the required overshoot. When it is unclear whether a correction is visible at all, step the correction on the real specimen at the delivered size, ask when viewers can first tell the pair apart, and keep that separate from which they prefer and whether reading changes; drop corrections nobody can detect. `scripts/font_probe.py` can expose glyph bounds for encoded characters so the construction can be inspected directly. To find size or balance outliers across a set of forms, compare each one's ink bounds (from `font_probe.py`), filled area, convex hull and geometric centre with its neighbours; no script here computes area, hull or centre, so measure them in the project's outline or image tool and say so in the project's notes. Use the figures to choose which forms to look at, and correct by eye.

### Optical margin alignment

For display lines, centred titles and pull-quote-like compositions, compare visible edges rather than forcing every glyph bounding box flush to the same line. Round or pointed forms and punctuation may need controlled overhang. Judge several real lines together, not one convenient character. A line set flush to its bounding boxes shows as a margin that looks indented wherever a line starts or ends with a round or pointed letter or with punctuation. Hang punctuation outward and let round and pointed letters overhang by only as much as brings the visible edge into line with the straight stems above and below; apply it per line in the renderer (a negative indent or margin, or a nudge of that line) and not as one global offset, and compare several real lines and the centred case, where both edges move.

Keep any overhang inside delivery-safe bounds and retest moving punctuation, diacritics and crop variants. `scripts/type_box_audit.py` checks geometric containment only; the optical decision remains visual. When words are laid out by weight (a word cloud or tag set), state the mapping from weight to size, measure each word's real drawn box in the renderer, try positions and reject any that overlap or leave the frame, check the accepted layout against the frame and safe region with `type_box_audit.py` (it does not check overlap or search for positions), and list the words that did not fit instead of shrinking them silently.

## 6. Set measure, leading and paragraph rhythm together

Line length, line height, tracking and alignment interact with the chosen face and content. Establish them as one reading system, then animate that system.

For sustained reading, compare complete paragraphs at intended width and size. The paragraph has failed when the eye lands on the wrong line after a return sweep (lines too long or leading too tight), a phrase is split across lines so it cannot be taken as a unit, justified text opens rivers or uneven word gaps, a ragged edge steps awkwardly, or paragraph breaks read as part of the block. Change the interacting settings together: shorten the measure or open the leading, break lines at phrase boundaries, and mark paragraphs with a space or an indent, not both. Choose the alignment from the language and the content: ragged for most running text, justified only when the measure is wide enough for even word spacing and the language supports it, centred for short display lines and not for paragraphs; then read the actual paragraphs at the intended size and viewing distance. For short display text, compare line breaks, line gaps and the negative-space shape around the lockup. Balance unequal masses by their perceived centres, not the geometric middle: a heavy word or image pulls the centre toward it, so counter it with position, direction or alignment, and remove one element at a time to see which ones carry the composition. Keep some space empty on purpose for a job (to isolate a word, give a reading rest, open an entry or exit path or carry the eye on), and do not let a later element fill it before it has done that job. Do not import a print line-length or fixed line-height number as a universal target.

## 7. Treat numeric typography as a distinct case

Changing numbers can reflow even when the surrounding label is stable. For counters, scores, prices, dates, timers and data labels:

- decide whether proportional figures or tabular figures better serve the job;
- compare the actual font's `pnum` / `tnum` support rather than assuming it exists;
- align decimals, signs and units according to the value relationship the viewer must compare;
- reserve enough measure for the largest realistic magnitude, separators and locale format;
- keep the underlying numeric value separate from its display formatting;
- test transitions where digit width, sign, unit, decimal precision or script changes.

Stable width is useful when values must not shove neighbouring information around. Proportional figures can be preferable when a number reads as editorial text. Choose by the comparison task, not by habit. A figure that counts or changes should pass only through values it can really take (whole numbers stay whole, a percentage stays in range, money keeps its decimals), land exactly on the supplied final value and hold it, show a missing or unknown value as such instead of counting through it, and show a break in the data (a reset or a gap) as a break; a figure computed from separate events, such as a ratio over a window, steps when an event arrives and does not glide as if it were watched continuously. When a change is shown against a prior value, name the baseline and the interval on screen, keep the sign, say whether the difference is absolute or relative and in what unit, decide whether to show the pair, the difference or both, and leave the settled frame unambiguous.

## Choose case from the reading job

Compare the actual words in the case treatments the brief plausibly supports: lowercase, mixed/title case, capitals, or real small caps when the font provides them. Choose from the required reading mode and exposure, not from a universal rule that capitals are always clearer or always harder. Brief identification can tolerate different word-shape and spacing behaviour from sustained reading.

Case changes width, word shape, texture, punctuation fit and line breaks, so retest the real string at the intended size and duration. When small caps are required, verify the font's actual feature or designed glyphs rather than faking them by shrinking capitals. If a case treatment damages recognition or reflow under motion, change the case or the surrounding hierarchy rather than compensating only with more exposure.

## 8. Prepare motion-ready structure without destroying text

Separate semantic units from animation units. A phrase, word, line, grapheme cluster, glyph outline or spatial group can be the correct unit. Preserve live text when localisation, accessibility, editing or responsive reflow still matters. Convert to outlines only when a specific form operation requires geometry and keep a recoverable semantic text source alongside it. When one type system carries several brand or theme variants, list what must persist (the distinguishing relation, rhythm and key forms) and what may change (face, axes, colour, layout, timing), build each variant by changing only the chosen channels from the shared base in a fixed order (base, then brand, then context), and render every combination that will be delivered instead of assuming that the combinations follow.

Before animation, define:

- stable resting state and readable hold;
- allowed reflow or line-break changes;
- which baselines/alignment relationships are invariant;
- which role may change weight, width, optical size or case;
- shortest/longest/localised variants;
- safe bounds for overshoot, blur, scale and travel;
- fallback behaviour when the intended face or feature is unavailable.

## 9. Failure diagnosis

| Symptom | Inspect first | Repair direction |
| --- | --- | --- |
| hierarchy exists only while moving | static role structure | rebuild size/weight/position before timing |
| centred label looks low or high | line metrics vs ink bounds | trim/compensate metric space, then judge optical offset |
| round/pointed letters look short | actual glyph bounds and specimen | correct lettering only if the font has not already done so |
| second typeface feels arbitrary | role distinction and shared structure | remove it, use a superfamily, or increase purposeful contrast |
| type scale feels mechanical | adjacent roles in real composition | rerun `type_scale.py` with another base or ratio and choose the roles again; preserve hierarchy, not the ratio |
| changing numbers jitter the layout | figure style, decimal/sign/unit alignment | choose tabular/proportional features and reserve measure deliberately |
| long/localised copy breaks the frame | stress strings and responsive rules | recompose hierarchy rather than merely shrinking everything |

## Completion

The type system is motion-ready when real content reads in its stable state, role hierarchy survives the harshest supported size/crop/language condition, actual font resources and features are known where material, optical corrections are based on visible glyphs rather than generic constants, and animation can vary the system without silently destroying those relationships.
