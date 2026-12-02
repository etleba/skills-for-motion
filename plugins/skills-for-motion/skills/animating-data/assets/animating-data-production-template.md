# Data Motion Worksheet

Fill this in for one animated chart, data transition or information sequence. Leave a line blank rather than guessing; a blank is a question to answer before building.

## 1. Question and form

- The viewer's question, in one sentence:
- What they should understand at the end:
- Audience, viewing conditions, size and duration available:
- Form (bar / point / line / small multiples / summary form / word field / other) and why:
- Delivery (frames and video / SVG / live interactive / print with code):

## 2. Data

| State | Source and version | Measured at | Unit | Definition | Denominator | Rows |
|---|---|---|---|---|---|---|
| before |  |  |  |  |  |  |
| after |  |  |  |  |  |  |

- Unit of observation and key field(s):
- `data_join.py` result (persist / enter / exit / re-entered / renamed / merged / split):
- Declared mappings and the aggregation for merges:
- Missing values and their kinds:
- Intervals: kind, level, method:
- Breaks (units, definition, denominator) and how each is shown:

## 3. Changes and stages

- `transition_plan.py` command:
- Axis domain change (none / grow / shrink / both):
- Stages in order, with start, end and hold:
- Declared overlaps (negative lags) and why:
- Pause points for viewer control:
- Clipping, interval and final-value checks: PASS / FAIL

## 4. Encoding, colour and text

- Channel for each quantity:
- Colour scale (categorical / sequential / diverging), midpoint and normalisation:
- `data_colour_scales.py` result and the pairs given a second cue:
- Number format and locale:
- Annotations anchored to stages, with reading-time check:

## 5. Build

Record the exact commands so the work can be rebuilt.

- Summaries: `data_summaries.py ... --input ... --output ...`
- Frames: `chart_transition_render.py spec.json --frames-dir ... --sheet ... --final ... --report ...`
- SVG: `data_motion_builder.py chart spec.json --output ... --report ...`
- Annotations: `data_motion_builder.py annotations --input ... --plan ... --output ...`
- Other:

## 6. Checks run

| Check | Command | Result (PASS / WARN / FAIL / NOT RUN) | What it showed |
|---|---|---|---|
| Keys and join | `data_join.py` |  |  |
| Plan and frame rules | `transition_plan.py` |  |  |
| Schedule dependencies | `transition_schedule.py check` |  |  |
| Colour | `data_colour_scales.py` |  |  |
| Pixels read back | `frame_value_readback.py render` |  |  |
| Delivered file decoded and read back |  |  |  |
| Contact sheet viewed |  |  |  |
| Played at real speed, on |  |  |  |
| Comprehension with viewers |  |  |  |

## 7. Equivalents and delivery

- Static comparison (settled state with before values, and a table):
- Text alternative (subject, change, result):
- Described change for narrated pieces:
- Pause, stop and step controls; reduced-motion result:
- Files delivered:
- Measured-at date shown as:
- Regeneration trigger and route; what a failed refresh shows:
- Not tested (hosts, devices, assistive technology, viewers):
