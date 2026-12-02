# User Control, Pausing and Repetition

> **Load when:** motion starts on its own, loops, repeats on every visit or action, scrolls, auto-advances or keeps updating; when a pause, stop or hide control, a bounded loop, a decaying emphasis or a presentation or live-show control has to be designed or checked.

## The control a viewer needs

Moving, blinking, scrolling or auto-updating content that starts automatically, lasts more than five seconds and sits beside other content needs a way to pause, stop or hide it, unless the movement is essential (WCAG 2.2 SC 2.2.2). Motion triggered by interaction should be possible to switch off when it is not essential (SC 2.3.3). Two cautions apply. The five-second figure is a criterion, not proof that anything shorter is harmless; a three-second loop that repeats endlessly is still endless. And a control only counts if it actually acts on the motion, keeps the useful state and lets the viewer resume on purpose.

Measure first. `scripts/motion_exposure_audit.py animation.gif --plays 0 --output audit.json` reports exposure per cycle and per minute, the longest continuous moving run and the time with a large share of the viewport changing, and warns when autoplaying motion exceeds five seconds or loops without end; add `--user-started` when the viewer starts it. `scripts/inclusive_motion_lab.py --mode motion --input events.json` triages a list of authored events (area, travel, zoom, parallax layers, repeats a minute, autoplay duration, flash rate, motion behind text) and names which ones need an alternative and what to try first; its numbers are screening defaults that the input can override. `scripts/host_preference_lint.py` finds autoplaying video without controls.

## Design the mechanism

| Decision | Rule |
|---|---|
| Where | visible, reachable by keyboard and touch, close to the content or one consistent global control; hover-only controls do not count |
| What it does | pause freezes the current frame and keeps its state; stop returns to the settled state; hide removes the content without losing its information |
| What survives | the readable text and its order, the current position, the result of the last action |
| Resume | a deliberate action, restoring from where it was or restarting cleanly as stated; no surprise restart on focus, resize or a visibility change |
| Automatic pausing | pause when the tab or element is hidden and say what happens on return; test the host's visibility mechanism |
| Host limits | a GIF's final delay is not a guaranteed permanent hold and play count depends on the container and the player; confirm on the delivered file and host |

Moving or auto-updating text (tickers, carousels, auto-advancing slides, rotating headlines) is the usual miss. The control must stop the movement, keep the text readable in its original order, leave the viewer in control of duration, and pause on focus or hover as well as through an explicit control. When motion is disabled or interrupted the final text is shown, in order, not a half-way frame.

## Bound every repeat

Bound a repeating animation by time, iteration count or visibility and input state, and settle on an informative still. Typical limits are a stated number of plays or seconds (for example a loading indicator that stops after a defined number of pulses or a defined time) chosen for the real use, not copied. Distinguish a continuing process from decorative movement:

- A process that really is continuing may keep an activity indicator, and the viewer can still pause it. When the indicator stops because it has run its bounded time, the still must say the work is continuing (text and a status role), not imply success or failure.
- Decorative motion stops. Ambient or episodic use (a banner that rotates, a mascot) gets a play count, a visible still and an optional replay.
- Define the restart: on revisit, on resume after a hidden tab, on user request. Say whether a finished animation may play again on the next visit.
- Static endings of finite animations need real support from the container: confirm the delivered file holds its last frame, not only the source.

## Repetition has a cost

Test a flourish at the frequency it will actually be seen, in the real context. If repetition delays an action or loses the effect, shorten it, suppress it after the first few uses, make it optional or vary the nonessential details, and keep stable interaction and semantic feedback. Twelve or more repeats a minute is where the triage tool starts flagging; the right number depends on the task. Variable detail and hidden surprises are creative options, not proven cures for habituation, and they are not a reason to introduce unpredictable rewards.

To inspect a delivered loop, play it at its real timing over several cycles in the real surrounding page or scene, and use the measurements to check the parts a person misses: seams, holds, recurring focal events and regions that should stay stable. Changed-pixel counts locate instability; they do not measure fatigue and do not prove accessibility. Use what you see to shorten, quiet, rephase, stop or replace the loop, then measure again.

## Emphasis tied to an event's age

A recent change can earn temporary motion without making an evergreen status animate for ever. Keep two clocks apart: the event's age (when the change happened) and the viewer's playback position (when they opened the page or resumed). Decay emphasis after a window measured in event age, replace it with the stable informational state, and define revisit and resume. On a revisit after the window show the settled state; on a revisit inside it continue the decay. Keep the age logic where the event time is known, not in an animation frame.

## Presentation builds and timed sequences

Builds and transitions made around spoken explanation need presenter control: the order of diagrams, labels and emphasis follows what is said, the advance is rehearsed on the actual display, and click-driven and timed (self-running) versions are both usable. Self-running versions need pause. Supply a coherent static version for any target or delivery mode that cannot play the motion, and make the build usable without unsupported animation features.

## Live show and playback control

A live or recorded show control is a recoverable temporal system. Define cue states, transitions, guards and priorities; choose the authoritative clock or timecode and the synchronisation tolerance; decide on purpose what an early, late or double trigger does, and make retriggers idempotent. Give the operator visible feedback of state, a manual override, a safe reset and a reconnect policy. Rehearse normal and failure paths on the real playback and display hardware, measuring latency and jitter. Screen flashing cues like any other flash, and keep the viewer's alternatives (captions, descriptions, a calm route) aligned with the cue list.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| a pause control exists but the text keeps moving | it pauses a timer, not the motion | tie the control to the moving element |
| stopped spinner reads as success | motion ended with no state | still says work continues |
| restart on every focus or resize | no defined restart | decide and test restart and resume |
| loop hides a hitch only on the third pass | seam not watched over cycles | watch several cycles; audit exposure |
| emphasis never decays | event age confused with playback position | separate the clocks |
| show control double-fires a cue | no idempotency | guard retriggers; log the clock |

## Completion checks

- [ ] Anything that moves on its own for over five seconds, or repeats without end, has a working pause, stop or hide, or is shown to be essential.
- [ ] Every repeat is bounded and settles on an informative still; restart and resume are defined.
- [ ] Repeated flourishes were tested at their real frequency; loops were watched over several cycles in context.
- [ ] Moving text keeps its order and readable state when paused or stopped.
- [ ] Presentation and live controls have a static or manual route and were rehearsed on the real hardware.
