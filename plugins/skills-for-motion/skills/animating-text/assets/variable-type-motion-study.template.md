# Variable Type Motion Study

Use this with the actual font and real copy before authoring an axis animation.

## Font resource

- Font path/resource:
- Font hash/version:
- Resolved family/style:
- Renderer/shaper:
- Language/script/direction:
- Requested delivery use:
- Licence/delivery terms checked from:

Run `../scripts/font_probe.py FONT --text "actual copy"` when a local OpenType font is available. Attach or record the report separately rather than copying every field here.

## Actual axes

| Axis | Name/purpose in this font | Min | Default | Max | Intended use |
| --- | --- | ---: | ---: | ---: | --- |
|  |  |  |  |  |  |

Do not infer missing axes or transfer numeric meanings from another font.

## Specimen set

Use the real display/body/numeric copy at the actual rendered sizes.

| Specimen | Axis location | Size | Aperture/counter/stem result | Spacing/reflow | Keep/change |
| --- | --- | ---: | --- | --- | --- |
| default |  |  |  |  |  |
| extreme A |  |  |  |  |  |
| intermediate |  |  |  |  |  |
| extreme B |  |  |  |  |  |

## Optical-size policy

- Does the font expose `opsz`?
- Actual rendered-size range:
- Should optical size follow rendered size, remain fixed or change at a staged state?
- Comparison against geometric scaling/static optical master:
- Difficult apertures, joins, spacing or fine details:

## Responsive states

| State | Frame/viewport | Type size | Measure/lines | Axes | Alignment/anchor | Motion change |
| --- | --- | ---: | --- | --- | --- | --- |
| narrow/small |  |  |  |  |  |  |
| nominal |  |  |  |  |  |  |
| wide/large |  |  |  |  |  |  |

Stress longest translated copy, numeric magnitude changes, fallback fonts and user scaling where supported.

## Axis sequence

- First single-axis test:
- Coordinated-axis test, if needed:
- Difficult intermediate state:
- Reflow policy during reading:
- Continuity to preserve during layout change:

Use `../scripts/variable_axis_sequence.py` for numeric interpolation inside declared ranges. Use `../scripts/type_motion_lab.py --mode axis` for an authored normalised keyframe plan. Neither tool inspects the font.

## Resolved-host check

- Font actually rendered:
- Synthetic/substituted style observed:
- Missing glyph/fallback observed:
- Metric or line-break difference:
- Final correction:
