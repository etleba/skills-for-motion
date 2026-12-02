# Verification, Accessibility and Handoff

> **Load when:** checking that a delivered data animation shows the data it claims (frame by frame, from its pixels), choosing the frames people review, stress-testing it, reading values out of a captured chart image, providing the static and text equivalents and audio description, or handing the work on.

## Contents
- Verify the data before the motion
- Read the delivered pixels back
- Representative frames and the contact sheet
- Stress the transition
- Reading data from a captured chart image
- Accessible equivalents
- Handoff
- Failure signatures
- Completion checks

## Verify the data before the motion

Before judging any animation, confirm the data under it: keys unique and typed (`data_join.py`), units, definitions and denominators comparable, ranges plausible, missing values declared by kind, filters and aggregations stated, and the data version recorded. Then confirm the plan: `transition_plan.py` with no FAIL means no frame clips a value, every interval contains its estimate, values move only in value stages, axes only in rescale stages, and the last frame shows exactly the after data. These are checks on the model; the pixels still have to be read.

## Read the delivered pixels back

A correct plan can still be delivered wrong: a renderer, an encoder, a resize or a host can shift, clip or recolour it. Read the values back from the frames:

`frame_value_readback.py render --report out/report.json --frames-dir out/frames [--every 10] [--tolerance-px 1.5] [--output readback.json]`

It checks the first and last frames, the frame nearest every stage start and end, and every Nth frame. In each, it finds marks by colour, groups them into connected components, assigns each to its expected mark by position, measures the bar top, the point centre or the line's centre in that column, maps the pixel back through the axis domain recorded for that frame, and compares it with the data value the report says should be showing. It finds the baseline with a Hough transform on the axis colour and compares it with where the scale puts zero.

- `value-mismatch` (FAIL): the pixels show a different value; the error in pixels and data units is reported.
- `mark-not-found` (FAIL): a fully visible mark is missing from the frame.
- `baseline-moved` (FAIL): the frame is shifted or the axis is drawn in the wrong place.
- `marks-overlap` (WARN): two same-coloured marks pass through each other and cannot be measured; that moment is also an identity-swap risk for viewers (see `data-identity-and-correspondence.md`).

Only fully opaque marks are compared, because a fading mark is blended with its background. Keep mark colours distinct from interval, ghost and missing colours so they can be found. After encoding to video or GIF, decode the delivered file to frames and read those back too.

## Representative frames and the contact sheet

`chart_transition_render.py ... --sheet sheet.png` lays out the first frame, every stage start and end, and the settled frame, captioned with the time and the active stage. Review it beside playback at real speed: the sheet shows structure; playback shows whether the eye can follow. Choose further frames by state, not by beauty: a quiet frame, the densest frame, a mid-transition frame of every stage, the extreme value, and the frame where marks cross.

Two quick structural tests on the key frames:

- **value groups:** blur or squint the frame down to a few values; the data marks, not the gridlines or decoration, should hold the strongest contrast, and the focus should still read;
- **build-up:** a chart composed from masses (plot area, mark group, labels) before colour and finish keeps its read when simplified; if the read depends on colour or texture, fix the composition.

## Stress the transition

Run the plan, the render and the readback on the hardest real cases, not only the convenient one:

- the largest data change (the biggest rescale, the biggest value jump);
- the densest data (most marks, most crossings in a reorder);
- the most categories entering and leaving at once;
- missing values appearing and disappearing, and an interval changing definition;
- the longest labels, the narrowest format, the largest font size;
- the fastest and slowest timing the delivery allows.

Push each dimension above and below its normal range, find the first function that breaks (identity lost, labels collide, the comparison no longer reads), and change the construction there.

## Reading data from a captured chart image

When the only source is a picture of a chart (a scan, a screenshot, a photo of a slide), recover the values in order:

1. **Rectify the plane.** A photographed chart is perspective-distorted; map the four corners of the plot area to a rectangle with a projective transform (inverse sampling), and check that gridlines come out straight and parallel. An affine fit cannot remove perspective.
2. **Prepare text for reading** separately from the marks: deskew, denoise, raise contrast and threshold a copy for OCR, preserving characters and rules; keep a faithful copy as the source.
3. **Find the axes:** `frame_value_readback.py lines chart.png --colour #57606a --peaks 4` lists the strongest straight lines of a colour (theta 90 is horizontal at row rho; theta 0 is vertical at column rho). Repeated texture can produce false lines; check them against the image.
4. **Calibrate and measure:** with two known values on each axis, `frame_value_readback.py image chart.png --colour #2f6db5 --kind bar --y-cal 304:0,40:50 [--x-cal 64:0,616:12] [--region x0,y0,x1,y1]` labels every component of the mark colour (8-connected) and converts each bar top or point centre to data values. Connectivity matters: inspect merged marks, fragments and holes.
5. **Name what you measured.** Component numbers are local to one image; match marks across images by position or a known key, never by component number.
6. **Validate any enhanced text** against the intended content: an upscaled or reconstructed label is checked by glyph shape and by OCR or a person reading it; an invented character is a failure, and re-rendering the label from the known text is stronger when the text is known.

## Accessible equivalents

Essential trends, values, states and conclusions need a route that does not depend on watching motion:

- **The static equivalent of a transition is the complete comparison:** the settled after state with the before values visible (ghost ticks, a delta label or small multiples), plus a data table. `--final final.png` and the SVG's still copy give the settled state; the table gives exact values.
- **Text alternative:** say the subject, what changed and the result ("Weekly bus, tram and train use, 2023 to 2024: Bristol rose from 27% to 41%; Cardiff's 2024 figure was suppressed"); put a longer description or the table adjacent when the short alternative cannot carry it.
- **Description of visual change** in narrated pieces: describe what changes, by how much and why it matters, fitted into gaps in the narration; when the gaps cannot carry it, offer an extended or alternative version.
- **Control:** auto-advancing data stories and live charts get pause, stop and step controls that keep the reading order; reduced motion leaves the settled state, not a blank.
- **No rapid tracking for exact values:** a viewer must never have to follow a moving mark to learn a number; the number is printed or tabled.

## Handoff

Hand over what is needed to rebuild and to trust the result:

- the data versions, keys, units, definitions and denominators, filters and aggregations;
- the mappings (renames, merges, splits) and missing kinds;
- the interval kinds, levels and methods;
- the spec, the plan (stages, times, critical path) and the commands that produced every file;
- the checks run, each with PASS, WARN, FAIL or NOT RUN and its receipt (plan, readback, colour, summaries);
- the static, text and audio equivalents;
- what was not tested (hosts, devices, assistive technology, comprehension with viewers), as NOT RUN.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| The plan passes but the video shows wrong bars | encoding, resizing or host changed the frames | decode and read back the delivered file |
| A bar cannot be found mid-reorder | same-colour marks crossing | `marks-overlap`; stagger or lanes |
| Values read from a photo are skewed | perspective not removed | projective rectification first |
| The reduced-motion view is a blank chart | still not provided | settled comparison still |
| A screen-reader user gets "animated chart" | alternative names the form, not the change | subject, change, result |

## Completion checks

- [ ] The data and the plan were checked before the motion.
- [ ] The delivered frames (or the decoded delivery) were read back with no FAIL; overlaps were reviewed.
- [ ] The contact sheet and representative frames were viewed, and playback watched at real speed.
- [ ] The hardest real cases were stressed.
- [ ] A static comparison, a table, a text alternative and controls exist.
- [ ] The handoff lists data, mappings, plan, commands, checks with results and every NOT RUN item.
