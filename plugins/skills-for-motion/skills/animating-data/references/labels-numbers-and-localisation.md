# Labels, Numbers and Localisation

> **Load when:** setting the text of an animated chart or information graphic: label roles, typefaces and sizes, changing numbers, number and date formats for a locale, reading time for annotations, scripts, translation and direction, user font scaling, or a weighted word field.

## Contents
- Give each piece of text one role
- Choose the face and the scale
- Changing numbers
- Locale formats
- Annotations: units, timing and reading
- Scripts, translation and direction
- Stress the text
- Weighted word fields
- Failure signatures
- Completion checks

## Give each piece of text one role

A chart's text has distinct jobs: title (the claim or question), axis labels and ticks (the scale), value labels (exact numbers), category labels (identity), annotations (explanation), source and date (where the data came from and when). Decide each job's semantic role, its relation to the marks and its timing together:

- **attach labels to what they label:** a direct label beside a line beats a legend the eye must shuttle to; a value label travels with its bar;
- **choose overlay or embedding:** a label over a mark needs separation (a halo or a contrasting surface, measured on what it sits on); a label inside a bar needs the bar to stay wide enough in every frame; decide which holds through the transition;
- **case:** short identifying labels can be capitals when glanced; sustained reading (annotations, captions) reads better in sentence case; test the actual words at the exposure they get.

## Choose the face and the scale

- Pick the typeface from a specimen at real size and rendering: figures (do 1, 7 and 4 read at 10 px?), confusable glyphs (I, l, 1; O, 0), apertures and counters that survive small sizes, and the real language's characters.
- Generate a starting scale (a base and a ratio), assign real roles, then hand-tune where the geometric progression fails: tick labels and value labels may need the same size with different weight; a title may need less size and more weight.
- Set annotation blocks for reading: measure, leading and alignment together, ragged right for left-to-right text, phrases kept together across line breaks, and recheck exposure time after any reflow.

## Changing numbers

- **Stable measure:** use tabular figures for numbers that change in place, align decimals and signs, and reserve the width of the longest value so adjacent content never jumps.
- **Interpolate in the number's own domain:** counts as whole numbers, percentages to fixed decimals, currency to its minor unit, dates by whole days. The chart tools do this from `chart.format` (`integer`, `decimals`, `percent`, `suffix`) and always land on the exact final value.
- **Precision:** show the precision the data support, no more. A count-up with three decimals implies a measurement that was never made.
- **Units:** keep the unit readable with the number ("41%", "3.2 m") and do not let it reflow as digits change.
- **Animate words whole:** move a label or annotation as a phrase; break it into words or glyphs only when that articulation helps the reading.

## Locale formats

Keep the value and its display separate: store the number or the ISO date, and format at render for the audience's actual locale (more specific than a country):

- decimal and grouping separators (1,234.5 or 1.234,5 or 1 234,5), digit shapes (Latin, Arabic-Indic, Devanagari), percent placement and spacing, currency symbol and position, negative signs;
- date order, month names, week start, 12- or 24-hour time, and the timezone the data are binned in;
- use a real formatting library for the runtime (CLDR data: `Intl.NumberFormat` and `Intl.DateTimeFormat` in a browser, Babel or ICU elsewhere); hand-written patterns miss cases.

Then inspect the formatted values while they change: digit widths, separators appearing as values cross a thousand, and mixed-direction runs (a Latin number inside right-to-left text).

## Annotations: units, timing and reading

Build annotation cue times with `data_motion_builder.py annotations --input notes.json --output cues.json`, anchoring each to the stage it explains with `--plan plan.json` and `"after_stage"`, and pass `--reading-rate` (words per second for this audience, measured, not assumed) to be warned when a hold is too short. Test whole animated text units at their real duration: full reading, a glance and recognition need different exposure, and an entering annotation competes with an exiting one. Check with sound off and on the real device.

## Scripts, translation and direction

- **Shape before animating.** Arabic joins, Indic clusters, Thai line breaks and combining marks must come from the shaping engine; never animate letters split from a shaped run. Check with a native reader.
- **Translate and retime.** Translated labels and annotations change length (German and Finnish expand, Chinese contracts); recompose containers, line breaks and holds for each language rather than shrinking text into the source layout.
- **Direction.** Build layout from logical directions (start and end), not left and right. Decide explicitly whether a time axis runs in reading direction or keeps left-to-right convention for the audience, and keep it the same across every chart in the piece; direction-bearing symbols (arrows, progress) follow the decision.
- **Pseudolocalise first.** Run the chart with expanded, accented, right-to-left pseudo-strings before translation arrives, to expose clipping, hard-coded text and fallback fonts; then retest with real translations and readers.

## Stress the text

Try the extremes before approving: the longest category name, negative and very large values, many decimals, missing values with their labels, the narrowest format, the user's largest font size and increased spacing. With user font scaling, recompute layout (labels wrap or move, margins grow) and keep the reading order; never shrink text back to fit the original composition. Exported video cannot scale text; give an alternative readable route (a transcript, a table).

## Weighted word fields

A word field (topics, tags, terms) sizes words by weight. Word size reads poorly as a quantity, so give exact values elsewhere when they matter. Build it with `scripts/word_field_layout.py --input words.json --png field.png --layout layout.json`:

```json
{"words": [{"text": "latency", "weight": 90}, {"text": "errors", "weight": 60}],
 "size": [640, 360], "rule": "area", "min_size": 12, "max_size": 64, "padding": 2, "seed": 7,
 "font": "path/to/font.ttf"}
```

- **Weight to size is explicit:** `area` makes a word's ink area grow roughly with its weight (font size with the square root), `linear` makes font size proportional; both map the lightest word to `min_size` and the heaviest to `max_size`. State the rule in the caption.
- **Real ink, not boxes:** each word is drawn in the actual font and its ink mask, grown by `padding`, is what collides.
- **Placement:** heaviest first along an elliptical spiral from the centre; `seed` rotates where the spiral starts, so a layout is reproducible.
- **Omitted words are reported,** never silently dropped: list them beside the field or enlarge the canvas.
- **Stable updates:** pass the earlier layout as `"previous"` (an object or a path) and every persisting word is tried at its old position first; the report lists words kept in place and words that had to move, so an update animates as a change instead of a reshuffle.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| The axis jiggles as numbers count | proportional figures | tabular figures, reserved width |
| A count-up shows impossible decimals | interpolation outside the number's domain | `format.integer` or `decimals` |
| 1,234 read as one point two | locale separators hand-written | locale formatting library |
| Arabic labels fall apart when animated | glyphs animated before shaping | animate shaped runs whole |
| German annotations clip | layout built for English | recompose per language; pseudolocalise |
| Captions vanish before they are read | hold shorter than reading time | `--reading-rate` check; viewer control |
| A word field reshuffles on every update | layout recomputed from scratch | pass `previous` |

## Completion checks

- [ ] Each text has one role, attached to its mark; label and mark contrast was measured.
- [ ] Changing numbers use a stable measure, their own domain and the exact final value.
- [ ] Numbers and dates are formatted for the real locale from stored values.
- [ ] Annotations are anchored to stages and hold long enough; text was stressed and pseudolocalised.
- [ ] Word fields state their size rule, report omissions and keep positions on update.
