# Reduced Motion and Equivalence

> **Load when:** nonessential movement must be replaced or reduced while the state change, hierarchy, information and task outcome survive; a reduced-motion version is to be built, compared, audited or tested; or a still, a cut or a fade must stand in for travel, zoom, parallax, loops, loaders, container transforms, view changes or animated images and SVG.

## What reduced motion is

Reduced motion is an alternate presentation of the same task and state information. It is not the original animation played more slowly, and it is not an empty page. List what the full motion communicates (facts, actions, status, spatial relationships, completion cues), mark each as essential or decorative, and carry the essential ones explicitly. Reduced does not always mean zero: small opacity or colour changes, short local movements and a little essential spatial movement can stay when they avoid the provocative characteristics (large displacement, zoom, parallax, rotation, continuous drift) and make the change easier to follow. Remove decorative loops and ambient motion first. Keep durations short so the alternate does not become a long fade.

The preference is a request about movement. It is separate from photosensitivity (see flash safety) and separate from the viewer's wish to stop things on demand (see user control).

## The preference in practice

- **Safest baseline:** author static styles by default and add motion inside `@media (prefers-reduced-motion: no-preference)`. Viewers who have never set the preference, and browsers that do not report it, get the quiet version. The opposite pattern (full motion by default, overrides under `reduce`) works only if every moving rule has an override; `host_preference_lint.py` finds the ones that do not.
- **Replace per component.** A universal `* { animation: none !important; transition: none !important }` also removes feedback that carries meaning (loading, success, focus movement). Use it only as a last resort and restore short fades for state changes.
- **Honour changes while the page is open.** A script that reads the preference once keeps the motion for a viewer who turns it on mid-task. Listen for the change, move to a valid still or reduced state from where the interface now is, and do not replay an entrance or break an input that is attached.
- **Give an in-page control as well.** Many people do not know their operating system setting, or use shared devices. A visible toggle that sets the same state is part of the design.
- **Embedded media does not inherit it.** An animated GIF, APNG or WebP in an `<img>` ignores the preference; SMIL inside an SVG ignores media queries; a video starts when told to. See "Animated images and SVG" below.

## Procedure

1. **Write the motion as tracks.** One entry per property change: id, property, role (`state`, `feedback` or `decorative`), keyframes with times, values and easing, and `repeat: loop` where it repeats. The input contract is `assets/motion-spec.schema.json`.
2. **Build a reduced variant.** `scripts/inclusive_motion_builder.py reduce --input motion.json --output reduced.json --strategy adaptive`.
   - `adaptive` (default) stops decorative and looping tracks at their rest value; cross-fades travel of 120 units or more and scale changes of 0.25 or more (the element appears at its destination and fades in); cuts rotations of 90 degrees or more; and attenuates the rest. `--travel-limit` and `--scale-limit` change the limits.
   - `--strategy attenuate --factor 0.2` scales every change toward its first value. It also scales the end state, so it is wrong for a track whose final position or size is the message.
   - `crossfade` and `cut` apply that one strategy to every spatial, scale and rotation track.
   - It writes only to `--output` and refuses to replace a file without `--force`.
3. **Compare the two.** `inclusive_motion_builder.py compare --input motion.json --reduced reduced.json` samples both (default 60 samples a second) and reports per track the path length, peak velocity, peak acceleration and moving time, the share removed per class (spatial, scale, rotation, other), motion that remains, and whether every state and feedback track still ends where it did. A changed end state or a removed track is a FAIL; a loop still running or velocity still above 80% of the original is a WARN. This compares property changes, not how the result looks.
4. **Audit the states.** `scripts/reduced_motion_audit.py states.json` compares, for each state, the facts a person can know, the actions they can take, the outcome, label, focus target, error and cancel paths and the transitions in the full and reduced versions; a state that is pending in the full version needs a `pending_indicator` in the reduced one. Where a reduced state names its rendering file and lists `text_facts`, the script checks the strings are in that file's text. Input contract: `assets/state-equivalence.schema.json`. This is a check of declared content. A state-reachability graph alone is not equivalence: labels, result ownership, focus, timing and cancel paths matter.
5. **Check coverage across channels** where the same fact must also reach text, audio or a programmatic state: `scripts/equivalence_manifest.py channels.json` lists requirements missing from a required channel and essential ones carried by only one kind of channel.
6. **Lint the code.** `scripts/host_preference_lint.py path/to/site` lists motion with no reduced-motion handling, scripted motion that never reads the preference, preference read once, SMIL with no reduced path and animated image types with no reduced source.
7. **Render both conditions.** `scripts/rendered_state_check.py page index.html --modes default,reduced-motion` loads the page in a browser with the preference emulated and counts the animations and transitions still running (with their targets) in each. Anything still running in the reduced condition is a WARN to justify, not an automatic failure.
8. **Exercise the real paths** in the reduced condition: the primary action, cancel, error, retry, completion, resize and navigation, and switching the preference in the middle of each. A manifest that describes the alternate path is weaker evidence than using it.

## Replacing common effects

| Full motion | Reduced form |
|---|---|
| swooping, sliding in from the side, large travel | cut to the state, or fade in at the destination |
| zoom and scale emphasis | cross-dissolve; local emphasis on the element (outline, weight) |
| parallax, scroll-linked travel | remove; still layers; fade at thresholds |
| bounce, elastic overshoot, spin, 3D rotation | direct settle, fade, or a small local change |
| endless loop or ambient drift | still rest state; run once and settle |
| staggered reveal across many items | all at once, or a short fade of the group |
| shared element or container transform | cut or fade at the destination, identity kept by position, label and focus |
| view or route transition | cut or fade; move focus and update the title and indicators with it |
| progress spinner or shimmer | static or very slow indicator plus text and a status role |

## Progress, waiting and placeholders

Choose determinate progress, indeterminate activity or an inline confirmation by what the system actually knows. Bind a determinate display to measured completed work, and handle completion, failure and unexpectedly long work without invented precision. In the reduced form the pending state must stay visible and programmatic: remove the spinner's rotation, keep a label such as "Uploading 3 of 5", and expose it with a status role or busy state. Never hide latency by removing motion and showing nothing. Texture or shimmer inside a bar is the first thing to stop; the bar's length and the text carry the value. A loading placeholder whose shape predicts the content is static (or very slowly changing) in the reduced form, and it must not suggest progress the system does not have. If the layout is unknown or the wait too short to justify a second state, use a simpler indicator.

## Entering, leaving, replacing

- **Entrance and exit.** Tie the visible motion to the element's real presence, layout space and interaction state. In reduced motion removal is immediate and also removes the element from the focus order; a hidden control that can still be tabbed to, or a collapsed box that still holds focus, is a defect. Define interruption and cancellation.
- **View and route changes.** Keep persistent context, say which element is the same one before and after, synchronise title, indicators, scroll and focus with the swap, and test forward, back, cancellation and reduced motion.
- **Visibility-triggered reveals.** Leave the content present and readable if the trigger or the animation cannot run, decide first entry, re-entry and cancellation, and do not replay on re-entry under reduced motion. Test rapid traversal and partial visibility.
- **Interactions with several timelines.** One owner for each visual value. When a preference changes mid-interaction, recompute from the current state; independent animations that each invent state are what break here.

## Animated images and SVG

- **GIF, APNG and WebP in an image element** cannot read the preference. Serve a deliberately designed still through `<picture>`: `scripts/inclusive_motion_builder.py snippet --animated hero.gif --static hero-still.png --alt "..." [--link URL]` writes the element with `<source media="(prefers-reduced-motion: reduce)">`, escapes the attributes and checks the alt text and that the still really is a still of the same shape. Write to a chosen output path; do not edit a page automatically.
- **Design the still.** The resolved title state, a poster that compresses several beats into one composition, a quiet view of the same world, or the most recognisable silhouette. Do not take frame zero: it may be empty or mid-transition.
- **APNG.** Full-canvas replacement and delta-over compositing need different blend and dispose settings. Reconstruct the decoded, composited sequence and its total time to verify the export. It is a good lossless-alpha branch where the target supports it.
- **Animated WebP.** Decide lossless or lossy, alpha and repetition, then decode and inspect. A "lossless" container cannot restore colours already lost in an indexed intermediate. Support varies by host.
- **SMIL in SVG.** Media queries do not reach SMIL. Give the file a settled base geometry that reads correctly in a host that does not animate, and add a CSS rule under `prefers-reduced-motion` that hides the animated group and shows a still group, or build the motion in CSS. Choose repetition and end-state behaviour on purpose, and note that SMIL and CSS easing defaults differ.
- **Video.** Start it paused when the viewer prefers reduced motion and give controls.

## When expression and reduction collide

When a wished-for effect conflicts with a reduced alternative, write down the specific collision, test the hidden assumptions, and separate differences of context, scale and sequence from a real trade-off. Keep both demands alive long enough to try a third construction (for example the expressive version for people who opt in, with a quiet version as the default). If they cannot both be met, choose a priority and inspect what the choice costs. Do not average the two and call it a solution.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| every transition is now a long crossfade | blanket replacement | cut or shorten; reserve fades for state changes |
| spinner gone and nothing says work is happening | removed motion, kept no pending sign | add text and a status role |
| reduced state is reachable but a control is missing | checked reachability only | audit facts, actions, focus and cancel path |
| end position changed after "reducing" | attenuate applied to an essential position | crossfade or cut that track |
| motion remains under reduced motion | unguarded rule, SMIL, image, script | lint, then rendered check |
| animation replays when the preference flips | entrance re-run on change | reconcile from the current state |
| the still is a half-drawn frame | frame zero used | design the still |

## Completion checks

- [ ] Essential facts, actions, status and completion are mapped between standard and reduced modes and still present in the reduced one.
- [ ] The reduced variant was compared with the original, every state and feedback track keeps its end state, and remaining motion is justified.
- [ ] Real interaction paths, including a mid-task preference change, were exercised in the reduced mode.
- [ ] Animated images, SVG and video have a reduced source or path; decorative loops are stopped or bounded.
