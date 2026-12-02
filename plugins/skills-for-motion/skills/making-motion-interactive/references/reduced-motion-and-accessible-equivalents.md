# Reduced Motion and Accessible Equivalents

> **Load when:** a person or host asks for less motion; motion carries information that another channel must also carry; moving text, loops or competing animation get in the way of a task; flashing or large moving areas are possible; or an animated or interactive element needs a text or audio equivalent.

Reduced motion is not no feedback. It removes what disorients or distracts and keeps what informs. For each state, decide the same thing the full version says and say it another way.

## 1. Replace the motion, keep the meaning

If information is available only through disorienting or rapid movement (a spin, a zoom, a parallax, a long slide), replace that path with a lower-motion or static equivalent that communicates the same state and the same hierarchy: a cut, a short fade, a change of colour plus a label, a position change without travel. Keep feedback for actions (the pressed state, the confirmation), keep waiting visible, and keep focus and orientation intact.

For each state, list what it communicates (facts), what can be done (actions), the status it announces, the outcome it leads to, where focus goes and how long information takes to appear. Compare the full and reduced versions with `python scripts/reduced_motion_state_map.py spec.json`. It fails a reduced state that loses a fact or an action, changes the outcome or the focus target, carries a fact only on motion or sound, or keeps a looping animation; it warns when the status wording changes or the information arrives later. The check compares what you declared; it does not replace turning the setting on in the real host and using the controls.

## 2. Give people control of moving text and long animation

Moving text that cannot be paused or stopped obstructs reading. Provide a user control to pause or stop, or a low-motion behaviour, and when motion is off or interrupted keep the readable state, the information order and control over duration. Auto-playing motion that lasts more than a few seconds needs a way to pause, stop or hide it.

Bound every repeating animation by time, iteration count, or visibility and input state, and let it settle into a stable state that still informs. Define restart and resume deliberately. Separate a continuing process (a progress indicator while work goes on) from continuing decoration, which should end.

## 3. Check what competing motion costs the task

Compare the task with and without competing layers, interruptions or peripheral motion. Look for missed information, reading regressions, lost place in the task and extra effort. Quiet, pause or remove the competing motion while keeping the cues the task needs. A looping background behind a form is the usual culprit.

## 4. Design from real mismatches, not an average user

Write concrete scenarios around a mismatch between a person and the environment, in its permanent, temporary and situational forms: one hand free, a bright screen outside, a noisy room, a tremor, a vestibular condition, a migraine. Prototype the alternative the scenario needs and test it under the relevant physical and attentional conditions.

## 5. Screen for flashing

Content must not flash more than three times in any one second unless the flashes are below the general and red flash thresholds. The general flash test looks for a pair of opposing changes in relative luminance of at least 0.1 where the darker state is below 0.80; the red flash test looks at saturated red. The area matters: the limit applies when the flashing area exceeds roughly a quarter of a 10-degree field (the field is about 341 by 256 CSS pixels at the reference size, so the limit is about 21,824 square pixels). Interface effects can flash without anyone intending it (a state flicker, a blinking highlight, a full-screen transition on a loop).

Capture the frames at a frame rate that is at least the display rate you care about, then run `python scripts/browser_frame_capture.py screen --frames-dir frames --fps 30 --css-scale 1 --viewport 1280x800`. It tracks every pixel, counts qualifying transitions in each one-second window, reports the general and red results and the flashing area, and fails when more than three flashes cover more than the area limit. It is a screening proxy, not a certified test. Correct the triggering sequence (slower, smaller, lower contrast, or a fade) and retest. A deliberately strobed physical piece (a zoetrope) is a different case: state the context, warn viewers, and do not ship it through a screen.

## 6. Measure how much of the screen moves, and for how long

To compare versions, integrate the area occupied by motion over a stated interval: screen-area fraction multiplied by time, so a constant-area event is its fraction times its duration. The `screen` report gives `moving_area` (area-seconds against the viewport you state, the peak changed fraction and the moving time). Use it to find long or widespread movement and to compare reductions under the same viewing conditions. Keep four things separate: peak area, overlaps among concurrent layers (pixels are compared, so overlaps count once), displacement and speed, and repetition. It is an exposure proxy, not a comfort, vestibular-risk or medical threshold.

## 7. Give audio and text equivalents

- **Visual action and state.** Make important visual action and state available through an audio description or a text equivalent that says what changes and why it matters. Fit spoken description around essential dialogue and sound, or choose an extended or alternative presentation when the gaps cannot carry the meaning. For live interfaces, announce state changes through a live region at an appropriate politeness.
- **Text alternatives.** Write the alternative for its context: the essential subject, action and result of the motion, or, when the image is a link or a control, its destination or function. Put longer explanation next to the element when it cannot fit in a short alternative. For a custom interactive widget, expose its name, role, state and value.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Reduced version shows nothing happening | Feedback removed with the motion | Keep status and confirmation |
| Task unfinished because of a loop in the corner | Competing motion | Pause or remove it; retest the task |
| A hover effect flickers | Unintended flashing | Capture and screen |
| Reduced mode still loops | Loop not disabled | Static state or finite cue |
| Screen-reader user cannot tell what changed | No equivalent | Live region, text alternative |
| Scenario tests pass but real use fails | Tested in good conditions | Test the stated mismatch |

## Completion checks

- [ ] Each state has a reduced equivalent carrying the same facts, actions, status, outcome and focus.
- [ ] Moving text and long animation can be paused or stopped; loops are bounded and settle informatively.
- [ ] Competing motion was compared against the task.
- [ ] Captured frames were screened for flashing; area and timing were stated.
- [ ] Moving-area exposure was compared across versions under one viewing condition.
- [ ] Audio, text and accessible-name equivalents exist where the picture carries meaning.
