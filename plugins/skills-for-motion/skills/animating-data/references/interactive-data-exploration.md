# Interactive Data Exploration

> **Load when:** the viewer drives the chart: filtering, brushing, zooming, sorting, drilling down, hovering for detail, scrolling a dashboard, switching tabs or views, waiting for data to load, undoing a change; or when testing whether an interactive chart helps people do the task.

## Contents
- Walk the task through every state
- Transitions the viewer starts
- Interruption and undo
- Selecting marks
- Details on demand
- Scrolling, paging and tabs
- Loading
- Drill-down and view changes
- Hierarchy by mode, and honest choices
- Raster charts and pointer mapping
- Measuring whether it helps
- Failure signatures
- Completion checks

## Walk the task through every state

Write the viewer's task (find the region that fell most, compare two products) and walk it through every state the interface can reach: initial, filtered, empty after filtering, loading, failed, zoomed, drilled down, interrupted. At each, ask: can the viewer see where they are, recognise the next action, connect it to the goal and understand what changed? Review interruption and recovery, not only the endpoints.

## Transitions the viewer starts

A filter, sort or zoom is a data transition and follows the same staging (see `staged-statistical-transitions.md`): exits, rescale, layout, values, reorder, entrances, each stage short enough to keep up with input. For interaction, shorter totals (a fraction of a second) and fewer stages usually serve better than the full explanatory sequence; never drop the rules that keep values inside the axis and identity attached.

## Interruption and undo

- **Retarget from what is on screen.** When a new filter arrives mid-transition, join the currently displayed state (not the old target) with the new data and plan from there; restarting from the original state makes marks jump.
- **Undo restores the data view:** the previous filter, sort, zoom and selection, with the marks animating back to where they were and the scroll and focus restored. A cosmetic reverse animation is not an undo. When an operation cannot be reversed (deleting a saved view), prevent or confirm instead.

## Selecting marks

- **Hit areas are separate from drawn size:** a 4 px point needs a target of at least 24 by 24 CSS px; in dense plots use the nearest mark within a radius (a Voronoi lookup) rather than enlarging every dot, and resolve ties predictably. Hit areas must not overlap and must not move away while the pointer is selecting.
- **A non-drag way exists for every drag:** brushing a range also works by typed or stepped start and end values; reordering also works with buttons or the keyboard; scrubbing also works with step controls. The alternative performs the action, with the same feedback and reversal.
- **Focus stays visible and in order:** keyboard focus on a moving mark keeps a distinct indicator that moves with it, is not hidden behind sticky headers or tooltips, and follows a meaningful order (left to right, by rank) rather than document order.

## Details on demand

- **Tooltips** must be dismissible (Escape), hoverable (the pointer can move onto them), persistent while needed, and reachable by touch through an explicit tap target; a fade delay does not fix a tooltip that disappears when approached.
- **Progressive disclosure** reveals secondary detail when needed while keeping the existence of the detail, and the current state, visible. Compare an always-visible version with the staged one; if viewers miss the detail, they cannot recover it.
- **Choice cost** grows with how hard the alternatives are to tell apart, not simply with their count: a long, well-ordered list of years is easier than six ambiguous filter names. When options are hard to tell apart, rename them by what they select, group or order them, or preview each, before cutting their number.

## Scrolling, paging and tabs

- **Keep context while scrolling:** a long dashboard keeps the current section's heading, units and axis in view as the viewer scrolls; test the hierarchy at successive real scroll positions.
- **Sticky summaries and legends** stay only while their context applies, never cover the data or trap focus, and leave when their section scrolls away.
- **Continuation cues** are truthful: a chart cut by the viewport edge, or a list with more items, shows that more exists, and the cue disappears when nothing more is there.
- **Paging or continuous scroll:** paging suits finding a known item and returning to a place; continuous scroll suits browsing. Either way, keep the viewer's position when data are appended or replaced.
- **Tabs** suit parallel views whose state should persist; they hide the other views, so do not split a comparison across tabs. Keep the active tab visible and focus inside the panel after switching.

## Loading

- A **skeleton** predicts the real chart's geometry (axes, plot area, the number of panels) with no fake values, and the data arrive into it without the layout shifting. When the layout is unknown, or the wait is too short to justify a second state, use a simple indicator or nothing.
- Loading data are not progress: use a determinate indicator only for known work (see `small-data-forms-and-summaries.md`).
- When loading fails, say so at the chart and keep the last good view (see `domain-change-uncertainty-and-missingness.md`).

## Drill-down and view changes

- **Shared element:** when a mark expands into a detail view (a bar into a breakdown of that bar), take the source and destination geometry from the real layout, move the container, clip and content together through the midpoint, and keep the mark's identity (colour, label) into the detail.
- **View replacement:** coordinate the change around persistent context (the title, the breadcrumb, the selected item), wait for the new data before revealing them, and synchronise title, scroll and focus with the transition. Test forward, back, cancellation and reduced motion.

## Hierarchy by mode, and honest choices

- Choose hierarchy by what the viewer is doing: comparing (equal visual weight for comparable options), scanning (structure and order), acting (one clear action). Re-evaluate when the interface changes mode.
- Live counters, rankings and countdowns must not manufacture urgency: no pulsing a number that is not changing, no reordering to push a choice, no hiding the option the viewer is looking for. Correct the hierarchy, timing, labels and recovery so the choices and their consequences stay clear.

## Raster charts and pointer mapping

Heatmaps and pixel-grid charts drawn on a canvas have a logical grid (one cell per datum), a backing store, a display size and a device pixel ratio. Choose nearest-neighbour scaling for categorical cells and smooth scaling only for continuous fields; test fractional scales and translation (cells must not become uneven); and map pointer coordinates through the same transform so the cell under the pointer is the cell reported.

## Measuring whether it helps

- **First action:** give an unfamiliar person a concrete task and watch the first action, errors and recovery; asking which element looks most prominent is not the test.
- **Controlled comparison:** compare variants on task success, errors and time with assignment, exposure and content controlled; inspect the uncertainty before crediting the motion.
- **Choose the measure from the improvement:** longer dwell on an animated chart may mean interest, confusion or waiting; pair a direct question (did they answer correctly?) with behaviour, and check the measure does not reward a failure.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Marks jump when a second filter is clicked mid-animation | transition restarted from the old state | retarget from the displayed state |
| Undo animates back but the filter is still applied | cosmetic reversal | restore the data view |
| Dense points cannot be clicked | hit area equals drawn size | nearest-mark lookup, 24 px targets |
| Brushing is impossible by keyboard | drag-only interaction | typed or stepped range |
| The tooltip vanishes when approached | not hoverable | hoverable, dismissible, persistent |
| The chart jumps when data arrive | skeleton geometry wrong | skeleton from real layout |
| Clicking a heatmap selects the neighbour cell | pointer not mapped through the canvas transform | shared transform |

## Completion checks

- [ ] Every interface state was walked with the task, including empty, loading, failed and interrupted.
- [ ] Viewer-started transitions follow the staging rules and retarget from the displayed state.
- [ ] Undo restores the data view; destructive actions are confirmed.
- [ ] Targets are at least 24 px; every drag has an alternative; focus is visible on moving marks.
- [ ] Tooltips, sticky elements, tabs and continuation cues behave honestly.
- [ ] Helpfulness was measured on the task, or reported NOT RUN.
