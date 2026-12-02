# Animating Text Production Workbench

Use this to organise the actual typography, timing and delivery decisions for a piece. Keep only fields that affect the work.

## Copy, audience and reading jobs

- Exact copy/source:
- Audience and viewing condition:
- Formats/devices/surfaces:
- Languages/locales:

| Text role | Exact content | Reading mode | Priority | Stable state required |
| --- | --- | --- | --- | --- |
|  |  | full-reading / glance / recognition / texture-transition (the cue-sheet schema's labels) |  |  |

Stress punctuation, numerals, longest/shortest content, mixed case and the smallest supported exposure before settling the hierarchy.

## Type system

| Role | Font resource | Style/axes | Size | Measure/leading | Case | Numeric figure policy |
| --- | --- | --- | ---: | --- | --- | --- |
|  |  |  |  |  |  |  |

- Pairing relationship/anchor:
- Optical alignment/overshoot corrections:
- Fallback resource and metric risk:
- User scaling/host preference risk:

Use `../scripts/font_probe.py` for actual OpenType resource inspection and `../scripts/type_scale.py` only as a starting ladder when a scale candidate is useful.

## Semantic motion and choreography

- Dominant phrase relationship:
- Type-image relation: overlay / embedding / interlock / transformation
- Largest meaningful animation unit:
- Smaller articulation that genuinely adds value:
- Glyph landmarks that must survive:
- Recognition point:
- Recovery/handoff point:

For detailed geometry and spacing study, use `type-choreography-study.template.md`.

## Cue plan

| Semantic event | Text unit | Timing source | Time/window | Required readable condition |
| --- | --- | --- | --- | --- |
|  |  | semantic / speech / music / sfx / picture / authored |  |  |

Keep semantic cue names separate from English word indices so translated versions can retime them. Use `kinetic-type-cue-sheet.schema.json` when a machine-readable cue contract is useful.

Use `../scripts/reading_timing.py` only for aggregate authored-threshold diagnostics, `../scripts/word_cue_sheet.py` only for mechanical starting subdivisions, `../scripts/temporal_type_optimizer.py` for explicit event scheduling, and `../scripts/caption_timing_lint.py` for caption interval/exposure checks.

## Variable and responsive type

- Actual axes/ranges:
- Optical-size policy:
- Difficult intermediate:
- Narrow/wide or small/large layout states:
- Reflow policy:
- Fallback/substitution behaviour:

Use `variable-type-motion-study.template.md` for a full axis specimen.

## Localisation and access

- Shaping environment and cluster policy:
- Logical direction/mixed-direction cases:
- Pseudolocalisation failures found:
- Real translation recomposition/retiming:
- Native-reader issues/corrections:
- Reduced/stable motion state:
- Caption/transcript/text alternative:
- User font scaling/spacing/forced-colour checks, when supported:

Run `../scripts/pseudolocalise.py` before translation as a layout/direction stress only, then test real translated content.

## Resource, render and delivery

- Exact font file/resource and version/hash:
- Actual licence/delivery permission checked:
- Renderer/shaper and feature settings:
- Live text / outlines / raster choice and reason:
- Linked/embedded resource strategy:
- Final dimensions/frame rate/player/codec or host:
- Smallest/native-size type state:
- Thin-feature/pixel-phase risk:
- Alpha/edge-colour treatment, if raster/masked:
- Final decode/render comparison against master:

Use `../scripts/kinetic_type_builder.py` only for its bounded SVG/CSS/measured-reflow creation operations. The target host still needs inspection.

## Difficult-state review

Compare the actual candidate at the states most likely to fail:

| Condition | What must survive | Observed defect | Local correction |
| --- | --- | --- | --- |
| recognition point |  |  |  |
| hardest midpoint |  |  |  |
| stable hold |  |  |  |
| longest/localised copy |  |  |  |
| smallest/native output |  |  |  |
| silent/reduced motion |  |  |  |
| final encoded/host render |  |  |  |

Use `../scripts/type_box_audit.py` for measured containment and `../scripts/type_motion_lab.py` for bounded diagnostic calculations where their inputs match the problem. Perceptual, linguistic, cultural and delivery judgements remain attached to the actual rendered result.
