# Targets, Reach and Focus

> **Load when:** sizing and spacing controls, including ones that move, shrink or reflow; predicting how hard a control is to hit; sizing a choice list; correcting repeated touch misses; testing one-handed reach; keeping keyboard focus visible and unobstructed while content moves; or making hover and focus content usable.

A control that looks fine can still be hard to select, easy to miss, or hidden at the moment it is needed. Judge selectability on the area that accepts the press and on the moment of the press, not on the drawn shape in a still.

## 1. Measure the hit area, not the drawing

Icons can be small while their controls are not. Measure the area that actually accepts the press, and make it bigger than the visible shape where the shape is small: extend the padding, or a pseudo-element, rather than enlarging the drawing. Scaling, morphing and reflow must not leave hit areas overlapping, nor move a target away while someone is selecting it.

WCAG 2.2 sets 24 by 24 CSS pixels as the minimum target size, with a spacing exception: a target smaller than that passes if a circle of 24 px diameter, centred on its box, touches no other target and no circle of another undersized target. Exemptions (a target inline in a sentence, one controlled by the user agent, an essential size, or an equivalent control elsewhere) must be claimed on purpose. Platform guidance for primary touch targets is larger (about 44 pt on iOS and 48 dp on Android); check the guidance for the host.

Read bounding boxes from the real layout (in a browser, `getBoundingClientRect` for each control) into `python scripts/target_acquisition_audit.py targets.json` with `"mode": "spacing"`. It reports each undersized target, the neighbours its circle meets and how much to enlarge it. Rerun after the change; a toolbar of 16 px icons 4 px apart fails, and the same row padded to 24 px passes.

## 2. Predict how hard a target is to hit

Fitts' law relates difficulty to distance and size: the index of difficulty is `log2(D / W + 1)` bits, and movement time is about `a + b * ID`, with `a` and `b` constants of the device and person (measure them; the script's defaults are placeholders). `D` is the distance to the target and `W` its width along the line of approach, not its smaller dimension unless you want the conservative case (`width_rule: "min"`).

Animation changes both terms. Give `mode: "fitts"` the pointer position and either a still target or `keyframes` (time, position and size). The script judges the target where and how large it is when the pointer arrives, by iterating until the predicted movement time and arrival time agree, and reports the penalty against the starting geometry. It warns when the target shrinks below 24 px on the approach axis, recedes, or is still moving when the pointer arrives. Fixes: keep the hit area at full size until the press completes; let a moving control settle before it is selectable; never shrink or retreat a control as the pointer approaches it.

With recorded trials (`trials` with endpoint and time), the script also reports effective width, 4.133 times the standard deviation of the endpoints along the approach axis, effective distance and throughput. These describe what people did rather than what the layout says.

## 3. Size a choice list by what must be discriminated

Choice time grows with the information in the choice, about `a + b * log2(n + 1)` for `n` equally likely alternatives, or with the weighted sum `p * log2(1 / p + 1)` when some are likelier. Treat that as a ceiling for unordered, unfamiliar lists; ordered, labelled or practised lists are searched, not scanned, so they cost less. Item count alone is not a universal limit: what matters is how many alternatives must be told apart. The signs that a list costs too much are people hesitating, re-reading or backing out of it, or a `mode: "hick"` estimate above the time the task allows: then group by meaning, or offer search, when a list is long, and remember that each added level adds its own pointing and attention. `mode: "hick"` computes the figures and compares a flat list with a grouped one (`groups`). Keep positions stable while items animate, so the person can use what they have learned.

## 4. Correct repeated touch misses by where and how they happen

Measure taps by screen location, grip and movement. Record where the person meant to tap and where they did. Separate a systematic offset (the mean, which is a bias) from random spread (the standard deviation). A bias is corrected by moving the effective hit region by that offset; uniform enlargement does not fix it and can overlap neighbours. `mode: "touch-offsets"` takes the targets and the taps (`intended`, optional `grip`, `screen` and `zones`), and for each zone reports the mean offset, spread, current hit rate, the hit rate after shifting, and the shift and margin that best raise the hit rate without sending taps to neighbours. Also test confusion with neighbouring targets, not only the hit rate of the intended one. A control that is moving, or at a screen edge, is the likeliest to show a consistent offset.

## 5. Test one-handed reach

Test primary actions with real grips and reach: left and right hand, small and large devices, with the other hand unavailable. Where the primary action is out of reach, move it, duplicate it, or bring it within reach without destabilising the grip or covering the feedback the person needs. A thumb covers part of the screen during a press, so feedback must not live under it. A bottom sheet, an animated menu or a pull-down changes what is reachable while it moves; test during the motion as well as after. One reach diagram does not fit every hand or grip.

## 6. Keep focus visible and reachable as content moves

- Render a focus indicator that is clearly distinguishable from the unfocused state and from its surroundings, in every theme and state.
- Do not let it fade with a transition so slowly that focus is invisible, or travel behind an overlay or a sticky bar.
- Correct obstruction by sticky content, overlays, clipping or animated containers. For sticky bars, set scroll padding (`scroll-padding-top` and `scroll-padding-bottom`) at least as large as the bars; `python scripts/scroll_trigger_sim.py bars.json` with `"mode": "sticky"` reports how much of each focusable the bar covers once the browser scrolls it to the edge. Where padding cannot be set (a third-party container) or the bar takes too much of a small viewport, shrink or hide the bar while focus is in the content below it, or move the bar out of the scrolling area.
- Check the actual focus order and destination, not only the drawing: after a transition completes, after content is inserted, after a dialog closes.
- Animated containers move their focusable children; confirm focus stays on a visible, reachable element while they move.

## 7. Make hover and focus content usable

Content that appears on hover or focus (a tooltip, a popover, a preview) must be dismissible without moving the pointer or focus (for example with the Escape key), hoverable (the pointer can move onto the content without it vanishing), and persistent until dismissed or the trigger is gone. A fade-out delay does not fix a target that disappears because the state ownership or the dismissal is wrong. Where hover does not exist (touch), provide an explicit trigger, such as a tap that toggles the content.

## 8. Check that small targets are not crowded

A target that is recognisable alone may fail among near neighbours. Compare the target alone and among its neighbours at the real size, exposure and attention position. Tell crowding (the target is visible but confused with flankers) from masking, low contrast or hidden information. Change spacing, make flankers less similar, or change the presentation; sharpening the detail rarely helps crowding.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Icon buttons are mis-hit | Hit area equals the drawn 16 px | Pad to 24 px or more; recheck spacing |
| A control is hard to hit only when it animates | Shrinks or moves on approach | Judge at arrival; hold full size |
| Hits miss in one direction | Systematic offset | Shift the region by the bias |
| Enlarged targets now collide | Uniform enlargement | Shift, then enlarge less; space targets |
| Focus ring vanishes under a header | Sticky bar covers it | Scroll padding at least the bar height |
| Tooltip vanishes when the pointer reaches it | Not hoverable | Keep it open while the pointer is on it |
| Only right thumbs reach the action | Reach tested one way | Retest both hands; move or duplicate |

## Completion checks

- [ ] Hit areas are measured from the real layout; undersized targets pass the 24 px circle test or have a justified exemption.
- [ ] Animated targets were judged at arrival time.
- [ ] Offsets and neighbour confusion were measured where touch errors occur.
- [ ] Primary actions were tested for one-handed reach, moving and settled.
- [ ] Focus is visible in every state and never covered; scroll padding is set.
- [ ] Hover and focus content is dismissible, hoverable and persistent, with a touch trigger.
