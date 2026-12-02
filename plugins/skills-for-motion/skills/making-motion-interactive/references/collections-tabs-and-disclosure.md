# Collections, Tabs and Disclosure

> **Load when:** choosing how a set of items is laid out and how it changes (rows, cards or an image grid); using tabs or staged panels; revealing secondary actions or detail on demand; setting information density; or reducing a wide table for a small screen.

These choices decide what an animated change has to preserve. A collection that can be compared, a panel that can be found, and a reveal that can be missed each need different rules.

## 1. Reveal secondary complexity without losing it

Hide secondary detail or actions to keep the surface calm, but keep two things true: people can tell the useful actions exist, and they can tell where they are. Compare the always-visible form with the staged one on a real task. Disclosure has a discoverability cost: if the reveal is missed (hover on a touch screen, a swipe nobody tries), the action must stay reachable another way, and recovery from a wrong reveal must be possible.

- Make a reveal available to keyboard and touch as well as hover.
- Keep the current state understandable while the staged part changes; do not move the content the person is reading to make room.
- Animate the reveal so that the neighbours keep their place (grow in place, reserve space), and give it a no-motion path.

## 2. Choose the structure from what people do with the items

| People need to | Structure | Why |
|---|---|---|
| Compare the same fields across items | Aligned rows (a table or list) | Fields sit in fixed positions, so the eye compares down a column |
| Inspect varied items one by one | Bounded cards | Each item is its own unit with its own content |
| Recognise images | An image grid | Recognition is by picture, not by field |

Keep information in predictable positions, and preserve the relationships that support the task when items enter, reorder or expand. A card boundary groups content but can make comparison harder; decorative alternating alignment breaks a repeated scan. When items reorder or change, move them as the same objects (see section 6 of `state-model-and-feedback.md` on keeping object identity) so the person can follow an item rather than re-find it.

## 3. Use tabs for parallel views whose state is kept

Tabs suit parallel categories or views that are peers and whose state can be retained. Test whether switching conceals information needed for comparison; if people have to remember a value from one panel to judge another, tabs are the wrong choice. Keep the active tab unmistakable and the other destinations discoverable (showing part of the next tab can signal more, and how much to show depends on the content, not on a fixed percentage). Preserve keyboard and focus relationships through panel changes: arrow keys move among tabs, the panel is reachable next, focus is not lost when the panel changes. Animate the panel switch without hiding the one thing the person came to compare, and make sure the new panel's content is ready before it appears.

## 4. Separate the complexity the content needs from the complexity you added

Some complexity belongs to the content; some is imposed by how it is presented (competing signals, arbitrary ordering, needless grouping). Reduce the imposed part without removing meaningful structure. Test understanding after regrouping, reordering or removing a competing signal, not just whether it looks tidier.

## 5. Set density from the task

Calibrate density to the task, the expertise of the people, the content and the input conditions. Adjust three things separately: the height of local components, the spacing inside them, and the spacing between regions. Compare a compact and a spacious version on the real searching, reading and selecting tasks. When controls become denser, keep their hit regions usable (run `python scripts/target_acquisition_audit.py targets.json` with `"mode": "spacing"` on the dense layout).

## 6. Reduce a wide table for a small screen

Choose among selecting the columns that matter, keeping identifying headers while the rest scroll, and stacking each record with its labels. For each option, list which comparisons survive and which are lost, and give a way to inspect the omitted relationships (a detail view, a column picker). If the table scrolls sideways, pin the identifying column and show a continuation cue that is true at each scroll position (see `scroll-viewport-and-reveal-motion.md`). When columns animate in or out, keep each row's identity.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| People never find the hidden action | Reveal on hover only | Add a visible or keyboard route |
| Comparing items is slow in a card layout | Cards hide shared fields | Use aligned rows |
| Items re-sort and the reader loses track | No identity in the animation | Move the same objects |
| A tab switch loses what was being compared | Information in separate panels | Show both, or do not use tabs |
| Focus jumps to the page top after a tab change | Panel swap without focus management | Move focus to the panel |
| Small-screen table loses the key column | Whole table scrolls | Pin the identifying column |

## Completion checks

- [ ] Hidden actions are discoverable and reachable another way if the reveal is missed.
- [ ] The structure (rows, cards or grid) fits what people do with the items; positions are predictable.
- [ ] Tabs hold parallel views; switching does not hide what needs comparing; keyboard and focus are intact.
- [ ] Density was compared on real tasks, with usable hit regions.
- [ ] A small-screen table states which comparisons survive and how to reach the rest.
