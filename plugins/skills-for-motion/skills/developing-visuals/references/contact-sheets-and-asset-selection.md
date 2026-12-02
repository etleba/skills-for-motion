# Contact Sheets and Asset Selection

> **Load when:** existing visual assets, frames or candidates must be laid out and compared before one is chosen, reused or edited; the right kind of image (icon, illustration, photograph, diagram or text) must be chosen for a job; or thumbnails need reviewing together and then at sequence speed.

## Contents
- Make a contact sheet that can be used
- Choose the kind of image
- Thumbnails first, then speed
- Tools
- Failure signatures
- Completion checks

## Make a contact sheet that can be used

Before selecting or editing from a set of existing marks, illustrations or frames, lay them out in a **labelled contact sheet** at a useful preview scale, with each cell labelled so the original file can be found again. Then compare identity, variants and reusable elements across the set before choosing, rather than choosing from file names or redrawing an established mark.

- Keep the preview scale honest: say what scale each cell is shown at, and use one scale factor when relative size matters. A small preview supports overview and not final-size reading.
- Put an index beside the sheet that maps every cell back to its file (and to a time, for video frames).
- List the inputs that could not be read; do not drop them silently.
- Reading the repository or asset folders for candidate images and metadata is a legitimate inspect-only step, but the sheet should serve the choice being made and not become a mandatory report.

`scripts/contact_sheet.py sheet inputs... --cols 6 --cell 240x160 --same-scale --output sheet.png --index index.json` builds it from images, folders or patterns, or from frames sampled out of a video (`--video clip.mp4 --every 1.0`, which needs ffmpeg and is reported NOT RUN without it). It labels each cell with its index and file name (or time), reports each cell's preview scale and native size, warns when the smallest preview is under 25 percent of native size, and lists unreadable inputs in the report. `select` picks representative frames (`style-frames-as-temporal-hypotheses.md`) and `profile` charts a sequence.

## Choose the kind of image

Choose icon, illustration, photograph, diagram or text from the **recognition, explanation, specificity and emotional role** the job needs at the **available size and time**. The choice changes the motion, the detail, the production and the timing:

| Need | Usually served by | Watch for |
|---|---|---|
| Recognition at a glance, repeated often | an icon or a simple mark | a tiny icon cannot carry a scene's explanation |
| Explaining a process or relationship | a diagram, with text where the diagram cannot say it | decoration that adds no relationship |
| A particular person, product or place | a photograph or a faithful rendering | detail that vanishes at the delivered size |
| Mood, world and emotional role | an illustration | a large illustration delaying a repeated action |
| A precise fact, number or instruction | text | text used as texture |

Test the choice at the delivered size and at the real repeat frequency: an image that explains well once can become a delay the tenth time. Where the size cannot hold the idea, change the form of image or the content, not just the scale. `scripts/styleframe_stress.py raster` shows where a mark or a line of type fails as the size reduces.

## Thumbnails first, then speed

Compare thumbnail frames **together** to expose repeated staging and unintended focal patterns that full-screen review hides: the same composition in three shots, a focal point that never moves, a strong contrast spent before the peak. Then watch the same material **at sequence speed**, because a contact sheet cannot show pacing, and a sequence at speed cannot show a repeated layout. The two answer different questions, and neither replaces the other. For a sequence use `scripts/contact_sheet.py profile` to chart tone, contrast, colour, detail and change, and review the frames beside the chart.

## Tools

`scripts/contact_sheet.py` (sheet, select, profile), `scripts/styleframe_stress.py raster`, `scripts/variant_board_manifest.py` to measure how different the candidates on a sheet are.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Cannot find the file behind a cell | no index | write the index with the sheet |
| Candidates look equal on the sheet and differ at size | preview too small | open the originals at delivered size |
| An existing mark is redrawn | it was never looked at | sheet the established marks first |
| Explanation lost at small size | the wrong kind of image | change the form or the content |
| Repeated layout across shots goes unnoticed | only full-screen review | review thumbnails together |

## Completion checks

- [ ] The sheet shows each cell's scale and has an index to the originals.
- [ ] Unreadable inputs are listed.
- [ ] The kind of image was chosen for the recognition, explanation and role needed at the delivered size and time.
- [ ] Thumbnails were reviewed together, and the sequence was also watched at speed.
