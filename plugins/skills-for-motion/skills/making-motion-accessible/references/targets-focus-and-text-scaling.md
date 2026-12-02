# Targets, Focus and Text Scaling

> **Load when:** controls move, resize, morph or reflow and still have to be hit, reached and seen; keyboard or assistive focus travels through animated content; hover or focus content appears and disappears; text must scale, reflow or take spacing overrides inside animated states; or a layout is compacted, cropped or restacked for another size or aspect ratio.

## Check it in a rendered state

The questions in this reference are about what a browser actually renders, so ask the browser. `scripts/rendered_state_check.py page index.html --viewports 1280x800,640x800,320x640 --modes default,reduced-motion --screenshots shots/` loads the page once for each viewport and condition and reports:

- every interactive target's size and spacing against the 24 CSS px rule below, overlapping hit areas, and exceptions it can see (inline links in a sentence, native controls whose size the browser sets);
- for each focusable element, whether focusing it changes how it looks, the indicator's contrast against its surround, and how much of the element is covered by other content once focused;
- horizontal scrolling at each width (two-dimensional scrolling at 320 CSS px is a failure of reflow);
- text newly clipped or overflowing when the text-spacing overrides below are applied;
- running animations in each condition (see the reduced-motion reference).

`rendered_state_check.py targets targets.json --minimum 24` applies the same size and spacing rules to a list of rectangles with no browser, and accepts `{"states": [{"name": "...", "targets": [...]}]}` so the targets of a mid-animation or reflowed state can be checked, which is where moving controls fail. Measure the states a person actually meets: before, during and after the move. One browser engine at emulated settings is evidence about that engine; real devices, other engines and assistive technology are separate tests, and are NOT RUN unless done.

## Target size and spacing

WCAG 2.2 SC 2.5.8 sets a floor of 24 x 24 CSS px for a target. A smaller target passes when a 24 px circle centred on its bounding box does not meet another target, or the circle of another undersized target. Exceptions cover a target in a sentence, a control the browser draws, an equivalent control elsewhere that does the same thing, and a size that is essential. The 24 px rule is a compliance floor, not a design target: platform guidance for finger input is 44 x 44 pt (iOS) and 48 x 48 dp (Android), and SC 2.5.5 asks for 44 x 44 CSS px at the enhanced level. Pass `--minimum 44` or `48` to test against a design target.

- Judge the selectable area and the space between controls independently of the drawn size. When a person cannot select a control reliably, enlarge the hit area beyond the drawing or separate the controls.
- Scaling, morphing and reflow must not produce overlapping hit areas, shrink a target below the floor in some state, or move a target away from under a finger or pointer during selection. A target that animates toward the pointer is easier than one that retreats; keep targets still during an approach.
- A moving or shrinking control is harder to acquire: effective target size and travel distance both matter, and animation can change either while the person is reaching.
- Measure touch errors by screen location, grip and movement. Separate a systematic offset (misses that cluster to one side) from random spread, correct the hit region or layout for the offset, and test confusion with neighbouring targets as well as the hit rate. A uniform enlargement can overlap neighbours and does not correct a directional bias.
- For dense interfaces keep hit regions usable when visible controls get denser; see "Density and restacking".

## Focus

Keyboard and assistive focus must stay perceivable and reachable while content moves. Visible focus is a baseline (SC 2.4.7); focused content must not be entirely hidden by author-created content such as sticky headers, overlays or animated containers (SC 2.4.11); and a stronger appearance (a 2 CSS px perimeter at 3:1 against the unfocused state) is the enhanced level (SC 2.4.13).

- Render a distinguishable indicator for every focusable element. `focus-not-visible` means focusing changed nothing the script can see. The browser's own focus ring counts and is drawn to show on any surround; a custom outline or ring is measured against its surround and warned under 3:1 (`focus-indicator-contrast`).
- Do not let a transition fade the ring in too slowly to see, travel it behind an overlay, or clip it with an animated container. Check actual focus order and destination as well as the drawing.
- Sticky headers, footers and overlays that appear as content scrolls are the usual cause of an obscured focus: `focus-obscured` and `focus-partly-obscured` report the covered share of the focused element. Add scroll padding, or change the sticky element.
- Keep a contextually useful action or summary available while scrolling with room for content and focus, and remove or change it when its context no longer applies; test entry, exit, resize, keyboard and overlap states, and do not trap focus.
- Navigation that appears when scroll direction suggests a return needs thresholds, persistence and a defined focus behaviour so small reversals do not make it chatter or hide a control in use, and a persistent way to reach it.
- When panels or tabs switch, keep the active state and further destinations discoverable and keep the focus relationship between tab and panel, and test whether switching hides information needed for comparison.

## Hover and focus content

Content that appears on hover or focus (tooltips, popovers, menus) must be dismissible without moving the pointer (Escape), hoverable (the pointer can move onto it without it vanishing) and persistent until dismissed or no longer relevant (SC 1.4.13). Give it a keyboard route and, where hover does not exist, an explicit touch trigger. A fade delay does not fix a disappearing target when state ownership or dismissal is wrong. `host_preference_lint.py` reports hover reveals with no focus equivalent.

## Alternatives to dragging and awkward gestures

Provide a way to do the same operation without dragging (SC 2.5.7), and check its feedback, intermediate state and reversal: reordering, scrubbing, moving objects and selecting in a timeline or data view all need an alternative that performs the action, not text that describes it. Test the primary actions through real one-handed grip and reach: move or duplicate an action so it is reachable without destabilising the grip or covering the feedback. A thumb-zone diagram is a starting hypothesis, not a measurement of different hands and grips.

## Entering information and recovering

- Authentication and expiring prompts need no memory, transcription or puzzle that is not essential; password managers and a usable alternative to a cognitive challenge must work, and animated challenges must not time out unreasonably.
- Information a person has already entered survives state changes, backtracking and error transitions; offer selection or reuse where repeat entry would otherwise be needed, and state genuine security or stale-data exceptions.
- For a recoverable action keep the previous state and provide a real undo that visibly restores the content, orientation and focus; where an action cannot be reversed, use prevention or a confirmation instead of a cosmetic reversal.

## Text scaling, spacing and reflow

Text must survive what people do to it. In the same page and in every animated state:

- **Resize to 200%** without loss of content or function (SC 1.4.4).
- **Reflow** to a 320 CSS px wide viewport without two-dimensional scrolling (and 256 CSS px high for sideways scrolling text) (SC 1.4.10). `rendered_state_check.py` takes `320x640` as a viewport; at 400 px or narrower a sideways scroll is `reflow-two-dimensional-scroll`.
- **Text spacing overrides** applied together: line height 1.5, paragraph spacing 2, letter spacing 0.12 and word spacing 0.16 times the font size (SC 1.4.12). The script applies them after load and reports text that becomes clipped or overflows (`text-spacing-clips`), and text already clipped (`text-already-clipped`). These values are floors that user overrides must not break, not design targets; design with more generous values (line height 1.5 to 1.75) and verify the layout survives the floors.

When text enlarges or reflows after a motion layout was designed, recompute geometry: masks, reveal distances, readable durations and hit areas all depend on the text. Preserve semantic reading order and interaction rather than shrinking the text to keep the original composition. Static exported media cannot scale live, so give it an alternative readable delivery. Fixed pixel root sizes and `text-size-adjust: none` defeat user settings (the lint reports both), and Android text in `sp` scales with the system.

## Density and restacking

- **Density.** Calibrate density to task, expertise, content and input. Adjust component height, internal spacing and the spacing between regions separately, compare compact and spacious versions on real search, reading and selection tasks, and keep hit regions usable when visible controls get denser. Do not apply one global shrink factor.
- **Wide tables on small viewports.** Select columns, keep identifying headers or stack records with their labels. Check which comparisons survive each transformation and give a way to inspect what was left out. A neat stack can destroy the side-by-side comparison that made the table useful.
- **Aspect ratios and crops.** Recompose focal hierarchy, type and spatial relationships for each materially different aspect ratio and content density, holding identity relationships fixed rather than coordinates. A crop alone loses information and can push controls and text out of reach.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| icons 16 px apart fail the spacing rule | drawn size used as hit size | enlarge hit areas or separate |
| control fine at rest, fails mid-animation | target checked in one state | run `targets` with a state per frame of interest |
| ring invisible in dark header | custom outline, low contrast | 3:1 against the surround, or use the browser ring |
| focused field hidden by a sticky bar | no scroll padding | add scroll-padding; change the bar |
| text clipped when users widen spacing | fixed-height containers | grow containers; avoid clipping |
| page scrolls sideways at 320 px | fixed widths | flow and wrap |
| drag-only reorder | no alternative | add buttons or keys that perform the move |

## Completion checks

- [ ] Targets meet the floor or the spacing exception in every state, including moving ones, and design targets where finger input matters.
- [ ] Focus is visible, reachable, in a sensible order and not obscured; hover and focus content can be dismissed, reached and kept.
- [ ] A non-drag way exists for each drag operation.
- [ ] 200% resize, 320 px reflow and the four spacing overrides were exercised in the rendered states, and clipping was found and fixed.
- [ ] Anything the browser check cannot cover (real devices, other engines, assistive technology) is marked NOT RUN.
