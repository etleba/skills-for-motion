# Scroll, Viewport and Reveal Motion

> **Load when:** tying motion to scroll position; revealing content when it comes into view; showing and hiding navigation as the person scrolls; keeping context, actions or a continuation cue on screen while content moves; choosing between continuous scrolling and pages; or staging a reveal across a viewport edge, a cut or a page turn.

Scroll gives motion four different jobs, and each fails differently. Decide which one you are building: scroll as position (progress follows the offset), scroll as trigger (visibility starts a clock), scroll as navigation state (chrome shows and hides), or scroll as location (what is where in a long surface).

## 1. Scroll-linked progress: ranges from real geometry

A scrubbed animation maps an interval of scroll offsets to progress 0 to 1. Define the interval from the geometry of the scroller and the subject, and check that every position the person can reach is meaningful.

For a subject with top `T` and height `h` in a scrollport of height `H` (offsets measured at the scroller's top edge), the view-timeline ranges are:

| Range | Starts when | Ends when |
|---|---|---|
| cover | the subject's top meets the scrollport's bottom edge: `T - H` | the subject's bottom leaves the top edge: `T + h` |
| entry | cover starts | contain starts |
| contain | the subject is fully inside (or, for a subject taller than the scrollport, covers it): `min(T + h - H, T)` | `max(T + h - H, T)` |
| exit | contain ends | cover ends |
| entry-crossing | cover starts | the subject's bottom meets the scrollport's bottom: `T + h - H` |
| exit-crossing | the subject's top meets the scrollport's top: `T` | cover ends |

For a subject shorter than the scrollport, entry and entry-crossing coincide, as do exit and exit-crossing; for a taller one they differ, and using the wrong one is a common error. Run `python scripts/scroll_trigger_sim.py geometry.json` with `"mode": "range"` (`viewport_h`, `content_h`, `subject_top`, `subject_h`, optional insets and custom `ranges`). It gives each range's start and end offsets, the progress at the top and bottom of the page, and warns when a range starts above the top (the animation is already part-way on load) or ends below the last scrollable offset (it never completes; add runway below the content or end the range earlier). Recompute on resize, since every number depends on the layout.

Decide whether a property tracks position directly (a scrubbed explanation, a reading-progress bar) or follows through a dynamic response (a spring that lags the scroll). Direct tracking stays correct at every offset and reverses exactly; a lagging response needs a settle and can overshoot a fast flick. Prefer properties the compositor can animate; test a reverse scroll, a keyboard jump to the end and a very fast flick. Where scroll-driven timelines are not supported, show the end state, so the content is complete without the effect.

**Layer displacement** (parallax and depth by scroll or viewpoint) maps layers to the input with different gains. Keep content readable at every offset, keep the relation between input and motion predictable, compare a static or reduced version, and test the range of real input speeds.

## 2. Reveal on visibility

Visibility starts a clock; it does not drive the frames. Decide: the visibility threshold and margin that start the reveal; what happens on first entry, on re-entry and on cancellation; and that content stays available when the trigger or the animation cannot run.

`"mode": "reveal"` replays a scroll trace (`trace` of time and offset) against the subject and reports each start, how many reveals were cancelled before finishing, replays, and the time the subject was at least 10 percent on screen while still hidden or mid-reveal. Act on it:

- Reveal once unless a replay is deliberate; replay only after the subject has left by a clear margin.
- Start early (a lower threshold or a positive margin) and keep the reveal short, so a person who scrolls briskly never sees blank space where text should be.
- Decide what a cancelled reveal does: finish, snap to the end, or reverse, never stop half-way.
- Test rapid traversal and partial visibility with the real scroll speeds, not a slow drag.

## 3. Navigation that shows and hides with scrolling

Reveal navigation when scroll behaviour suggests the person wants to go back or change direction, and reclaim the space during continued travel. Small reversals must not make it chatter and it must not vanish from under a hand that is using it. Define a reveal distance (accumulated reverse travel), a hide distance, an always-visible zone at the top of the page, a minimum persistence, and the rule that navigation stays while focus is inside it. `"mode": "chrome"` replays a trace and reports the toggles against the naive version that toggles on any reversal, with the rate per second. Provide a persistent route back to the navigation for people who do not scroll upward (keyboard, switch, screen reader).

## 4. Keep context and actions on screen

- **Context.** Test hierarchy at successive real scroll positions, with the real movement states. A long section can lose its heading while the eye stays near one place. `"mode": "context"` lists the scroll ranges where the section filling the viewport has no heading visible; fix them with a sticky section label, a running header or a local cue, not by relying on what scrolled away.
- **Actions.** A contextually useful action or summary may stay available while scrolling if it leaves room for content and for focus and goes away or changes when its context ends. Test entry, exit, resize, keyboard and overlap states. `"mode": "sticky"` reports how much of each focusable a sticky bar covers when focus scrolls it to an edge, and the scroll padding that prevents it.

## 5. Show a truthful continuation cue

When a complete-looking composition would hide that more follows, show a cue at the viewport boundary: a partly visible next item, spacing, or an explicit mark. It must be true at every scroll position and in every viewport size: the cue must not disappear unexpectedly, and must not promise content that is not there. `"mode": "continuation"` scans scroll positions for places where an item edge or gap lands within a few pixels of the viewport edge and nothing is cut, and lists those ranges. Change item heights or spacing so some part of the next item always shows, or add the cue. At the true end the cue goes away.

## 6. Choose the hierarchy for the task, and rank for motion

Hierarchy follows what the person is doing now: comparable navigation choices get coherent visibility, scanning needs meaningful structure, and actions with different roles look different. Re-evaluate when the interface moves between these modes. An animated navigation change must not falsely privilege one destination, or turn an informational state into an apparent demand. When it does, give the destinations equal treatment again and move the emphasis to what the person asked for, or quieten the informational state (no pulse, no motion toward it); check with a first-action test that people still choose their own destination.

Rank content by what must be understood, then allocate visual weight, entry order, isolation, hold, stillness and sound in that order. A hierarchy that is right only in a paused frame is wrong: judge it as it moves.

## 7. Continuous scroll or pages

Choose by what the task needs: narrative continuity, discovery, finding a known item, a sense of progress, and returning to a place. Continuous scrolling suits discovery and narrative; pages and bounded lists suit locating a known item and returning. Combine them when both needs exist. Whichever you choose, keep location and meaningful navigation when content is appended or replaced: restore position after navigation, keep anchors stable while items load above, and give a way back to the top. Do not prescribe infinite scrolling for all discovery, or pagination for every search. The signs of the wrong choice are people losing their place after going back, items jumping while new ones load above, and a known item that cannot be found again; test by opening an item deep in the list, going back, and checking that position and focus return, and by finding a named item with each option.

## 8. Place a reveal across the boundary that hides it

A reveal that relies on a boundary (a page turn, the edge of the viewport, a cut, a slide advance, a controlled interaction) must be staged against the real boundary. Inspect what the audience can already see before it: a surprise placed where the setup is already visible has no force. Allocate setup and reveal time and space to the delivery format and the reading direction. Where the end of a sequence is deliberately open, leave enough orientation that the next scene or interaction still makes sense.

## 9. Navigable spaces

For an environment people move through, define landmarks, circulation, camera zones, scale and the density of its modules, with the lighting and continuity conditions that keep the space readable. A pretty set that cannot be navigated is scenery, not staging: test it by moving through it as the audience would.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Animation is half done on load | Range starts above the first viewport | Move the start or the subject |
| Animation never completes | Range ends beyond the last offset | Add runway or end earlier |
| Entry range wrong for a tall block | Used the crossing definition | Use entry and contain for tall subjects |
| Text blank while scrolling briskly | Reveal starts late or runs long | Earlier start, shorter reveal |
| Navigation flickers on small reversals | One threshold | Reveal and hide distances, persistence |
| Headings lost in long sections | No local context | Sticky label or running header |
| Focus hidden behind a header | Scroll padding too small | Set it at least the bar height |
| People think the list has ended | Gap on the viewport edge | Adjust spacing or add a cue |

## Completion checks

- [ ] Scroll ranges come from the real geometry and are reachable; recomputed on resize.
- [ ] Reveals start once, early enough, and finish or snap when cancelled; content is available without them.
- [ ] Navigation chrome has thresholds, persistence and a persistent alternative.
- [ ] Headings, actions and focus stay visible; scroll padding is set.
- [ ] Continuation cues are true at every position and end at the end.
- [ ] Hierarchy was judged in motion, at real scroll speeds.
