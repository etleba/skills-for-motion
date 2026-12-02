# Encoding, Channels and Form

> **Load when:** choosing how data become marks before anything moves: which channel carries each quantity, whether to show a chart at all, how dense it can be, whether several views beat one animated view, how a table survives a small screen, and how category symbols and legends are chosen and tested.

## Contents
- Start from the question
- Assign one feature per distinction
- Separate needed complexity from imposed complexity
- Test embellishment for reading and for memory
- Calibrate density to the task
- Map data into an expressive scene
- Small multiples or one animated view
- Wide tables on small screens
- Symbols, legends and list markers
- Recompose for each format
- Failure signatures
- Completion checks

## Start from the question

Write the viewer's question in one sentence before choosing a form ("Which region grew most since 2023?", "Is the rate inside the target band?"). Then pick the channel the question needs:

| The viewer must judge | Channel | Notes |
|---|---|---|
| magnitude, compared | position along a common baseline, or length from zero | bars start at zero; dots may not need zero |
| a share of a whole | segments of a stated whole | say what the whole is; see `small-data-forms-and-summaries.md` |
| order, time or place | position on an ordered axis or a map | equal spacing must mean equal intervals |
| category or state | shape first, hue second, position where possible | hue alone fails under colour-vision deficiency |
| a relationship | a line or edge | only when the relation is defined in the data |
| an exact value | text | a mark shows shape; text shows the number |

Keep the units, the denominator, the interval and the scale on the frame, in the caption or in the accessible description whenever the viewer needs them, and keep an exact reading somewhere when the mark only shows shape.

When one mark carries two quantities (colour and size, position and opacity), test whether they can be read apart: ask for each quantity alone on a few marks and check the answers. If size changes how a colour is read, or a colour changes how big a mark looks, split them across marks or panels.

Choose between chart, icon, illustration, diagram, photograph and plain text by the recognition the moment needs at the size and time available. A tiny icon cannot explain a process; a chart is wrong when one number answers the question; text is the right form for a single exact value read once.

## Assign one feature per distinction

List the distinctions the viewer must make (which bar is ours, which points failed, which line is the forecast) and give each its own visual feature. Then:

1. **Check interference.** Vary a feature that carries nothing (random hues on bars, jittered sizes) and see whether finding the relevant mark gets slower. If it does, remove the irrelevant variation.
2. **Reinforce one meaning, or encode two quantities, never both by accident.** Red plus a cross for "failed" is reinforcement and helps. Red for "failed" plus size for "volume" is two quantities, and in a small mark one will hide the other.
3. **Test conjunctions.** A target defined by two features at once (red AND square) is found by serial search, slowly. When the viewer must spot it at a glance, make it differ by a single feature from everything around it.
4. **Treat motion as a feature.** One moving mark among still ones pops out; many moving marks destroy pop-out, and the moving one the viewer needed is lost. Let at most one group move while the viewer is searching.

Category labels on a legend do not make channels independent; only the viewer's reading does.

## Separate needed complexity from imposed complexity

Complexity the data need (many series, real interactions) stays. Complexity the drawing adds goes first: heavy gridlines, boxes, legends far from their marks, 3D, duplicated labels, decorative textures, ornamental motion. Then:

- regroup marks that belong together, reorder by the variable the question uses, and remove competing signals one at a time;
- after each change, ask a viewer the chart's question and check the answer and the time it took;
- stop removing when an answer gets worse; that last item was needed.

Pixel entropy or edge counts can flag a busy frame, but they are proxies. The test is whether the question gets answered.

## Test embellishment for reading and for memory

A pictorial or narrative cue (an icon at the series end, a drawn background that names the subject) can help people remember a chart. Test it, do not assume it:

1. Make a plain and an embellished version with the same data and layout.
2. Measure immediate reading: the chart's question, answered with accuracy and time.
3. Measure delayed recall: after a gap (at least ten minutes, ideally the next day) ask what the chart showed.
4. Keep the embellishment only if recall improves and reading does not get worse.

Embellishment must never distort the encoding: pictographs scaled in two dimensions exaggerate by the square, 3D bars hide their tops, and a background image that crosses marks changes their apparent colour. When one does, scale pictographs by count or along one dimension, use flat bars, or put the image behind a plain plot area, then repeat the reading test.

## Calibrate density to the task

Density is three separate settings: component height (row, bar, cell), padding inside components, and spacing between regions. Adjust them separately, by task:

- **Search and scan** (find the outlier) tolerate high density.
- **Reading and comparison** need breathing room between groups and stable alignment.
- **Selection** needs targets of at least 24 by 24 CSS px however dense the drawing gets; the drawn mark can be smaller than its hit area.
- **Expertise**: a daily expert reads denser displays than a first-time viewer.

Compare a compact and a spacious version on the real task (time and errors), not on preference. When density changes in motion (a dashboard switching modes), keep a location cue (headers, axis, selected row) fixed so the viewer does not lose their place. Build the spacing from the content's own rhythm: a small set of distances for inside a mark group, between related items, between components and between regions, with explicit exceptions where optical alignment needs them, and check it again after the layout reflows.

## Map data into an expressive scene

When a variable drives a scene property (density of particles, terrain height, light level, weather, growth, the speed of a passage), write the mapping as a function before animating:

- the variable, its unit and the range observed;
- the property, its range and its limits (light saturates, density clumps, growth hides behind occlusion);
- the function (linear, log, stepped) and whether it is monotonic;
- what the scene cannot show (exact values, small differences, uncertainty).

Then test it: show two states and ask which is larger. If viewers rank them wrongly, change the mapping. The metaphor must never reverse or exaggerate the fact (growth for a decline, a storm for a 2% change). Keep an exact reading available: a label, a scale, a caption or a table beside the scene.

## Small multiples or one animated view

Animation is strong at showing what changed between two states and weak at comparison across many. Prefer a row or grid of small multiples when the viewer must compare several series at once (each region's trend), and an animated transition when the viewer must follow one change.

For small multiples:

- **shared scale** for every panel when values are compared across panels; free scales only when the shape of each series matters more than its level, and then say so on the panels;
- **same units, same order, same size**; order panels by a meaningful variable (latest value, region), not alphabetically by default;
- **local labels** on each panel, and one shared axis label;
- **highlight** the panel the story is about in place rather than enlarging it.

When panels enter or change together, choreograph them: rank them by priority, decide the entry order and whether they move independently or as one, keep a reading direction, assign any narration to one panel at a time, and bring the set to rest together before the viewer is asked to compare.

## Wide tables on small screens

A table with more columns than the screen holds needs a deliberate transformation:

| Transformation | Keeps | Loses |
|---|---|---|
| select columns for the question | row-wise comparison on those columns | the omitted columns |
| sticky identifier column with horizontal scroll | every value, row identity | the overview of a whole row |
| stack each record as label: value pairs | every value with its label | side-by-side comparison between records |
| summary row plus detail on demand | the headline comparison | immediate access to detail |

Name the comparison the transformation removes, and give a way back to it (a column picker, a scroll with sticky headers, a "compare" view). When the layout changes between widths, keep each record's identity so a viewer following one row can find it again. Check each width against the question: make the comparison the table exists for on the device, and if it needs scrolling back and forth or remembering another screen, choose another transformation.

## Symbols, legends and list markers

- **Symbol, label or both.** Choose a category symbol by how directly it depicts the meaning, how familiar it is, and how much detail survives at size. When meaning is ambiguous, compare symbol only, label only and both; "both" is usually right for categories a viewer must name.
- **Test interpretation openly before revealing the answer.** Show the symbol, ask what it means, then test it in the real task. Seeing the object, understanding the meaning and choosing the right action are three different results; add a label when they diverge.
- **List and legend markers** earn their place only when they distinguish items or signal a shared action. Repeated identical bullets beside legend entries add noise; remove them or let them carry the series colour and shape.
- **Rows, cards or a grid.** Use aligned rows when people compare common fields across items, bounded cards when items differ in kind, and an image grid when recognition is visual. Keep each field in a predictable position when items enter, reorder or expand.
- **A highlighted mark among similar neighbours** can be hard to find even when it is perfectly visible (crowding). Compare the target alone and among its neighbours at real size; if it is only lost among them, increase spacing or make it less similar to its flankers instead of sharpening it.

## Recompose for each format

Recompose a chart for each materially different aspect ratio and density rather than cropping or scaling it: horizontal bars with labels beside them in a tall frame, vertical bars in a wide one, fewer ticks on a small one, labels moved inside or beside marks. Hold the identity relationships (which colour is which series, which order) fixed, not the coordinates.

## Failure signatures

| Signature | Likely cause | Fix |
|---|---|---|
| Viewers read the right chart wrongly | channel does not match the question | rechoose from the table above |
| The target is slow to find | irrelevant variation, or a conjunction target | remove the variation; make the target differ by one feature |
| Two quantities in one mark are misread | combined encodings interfere | split across marks or panels |
| Viewers answer faster after removing a decoration | imposed complexity | keep it removed |
| A scene metaphor reverses a trend for viewers | mapping not monotonic or saturating | rewrite the mapping; add an exact reading |
| Comparison across series fails in an animation | animation used for overview | small multiples |
| A stacked table loses the comparison it was for | wrong transformation | sticky identifier column or column selection |

## Completion checks

- [ ] The question is written down and each quantity has a channel chosen for it.
- [ ] Units, denominator, interval, scale and an exact reading are available where the viewer needs them.
- [ ] Each distinction has one feature; irrelevant variation was removed; combined encodings were tested apart.
- [ ] Decorations and embellishments were tested against the question (and recall, where kept).
- [ ] Density was set per task with targets of at least 24 px.
- [ ] Any expressive mapping is written as a function with its limits and an exact reading.
- [ ] Small multiples share scale, units and order, or say why not.
- [ ] Category symbols were tested openly and in the task; legend markers distinguish something.
