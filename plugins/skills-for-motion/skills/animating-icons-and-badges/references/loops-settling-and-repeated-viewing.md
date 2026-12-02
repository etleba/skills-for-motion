# Loops, Settling and Repeated Viewing

> **Load when:** deciding whether a compact artefact plays once, a few times, loops or stops; building or repairing a loop seam; diagnosing a delivered loop; or deciding how emphasis behaves on revisits, remounts and repeated exposure

A badge is seen again and again, often at the edge of attention. What delights once can annoy on the tenth view and distract from everything around it.

## Choose the play policy from what the motion means

| Motion meaning | Policy |
|---|---|
| A state changed (passed, released, merged) | play once, settle on the new state |
| A check was just performed | one sweep, then the timestamp carries the truth |
| Something is in progress right now | loop only while it is truly in progress, then stop on the result |
| Brand character or decoration | play once, or a few times, then rest; never a permanent loop in a badge row |

Bound every repetition by time, iterations or visibility, and settle into an informative still state. Distinguish a continuing process (a running build) from continuing decoration; only the first earns a loop, and only while it is true.

Auto-playing motion that lasts more than 5 seconds next to other content needs a pause, stop or hide mechanism (WCAG 2.2.2). An image badge has no in-image control, so keep its total motion under 5 s and let it end on a complete still frame. `badge_media_inspect.py` and `badge_loop_audit.py` compute the total from the real play count.

Play counts differ by format and host: a GIF's loop field commonly means "repeat this many more times" (field 2 plays three times, no field plays once, 0 loops forever), an APNG's `num_plays` and a WebP's loop count are total plays with 0 meaning forever, SMIL `repeatCount` and CSS `animation-iteration-count` are total plays. Confirm on the target host.

## Age-gate emphasis, do not tie it to playback

A "new", a highlight or an attention pulse should depend on how long ago the underlying event happened, not on how long this viewer has been on the page or how often the component has remounted.

- Keep two clocks apart: the event's age (when the real state changed) and the viewer's playback or session position (when this render began).
- Decay or drop the emphasis once the event is older than its useful window, and replace it with the plain informational state. Set that window per event type ("new" for 7 days after a release, a failure highlight until the next green run).
- On revisit after the window, show the settled state immediately, not a replay. On revisit within the window, continue the decay from the event's real age.
- A badge image generated at build time can only know its generation time. Put the age logic where the event time is known (the generator, or a live endpoint) and print the date.

## Separate relative timelines from absolute time

An animation's timeline counts elapsed frames since it started; it pauses in background tabs, restarts on reload and runs from cached copies. A clock, a countdown or a "live for 3m" label driven by animation frames drifts and lies. Derive any absolute time from an authoritative source on update, show the stated timestamp when the host cannot run a live clock, and never imply wall-clock freshness from an image animation.

## Design the seam

When a seamless loop is genuinely needed:

- **Close the cycle in time.** Give every animated property an explicit period and phase, and sample so the last frame flows into the first like any other step. Do not end on a duplicate of the first frame: the opening state is then shown twice per cycle, a visible hitch. Several sub-loops must share a common period or deliberately run quasi-periodic.
- **Check speed as well as position across the wrap.** Matching positions with different speeds still pops.
- **Cross-fade only with care.** Overlapping the end into the start with a dissolve hides a mismatch but doubles structure, alpha and texture during the blend; inspect those frames.
- **Hide a reset only behind real cover.** A reset concealed by an occluder or a dark beat must restore every dependent state (trails, shadows, labels) before it becomes visible.
- **End by recreating the start causally.** An ending that empties, closes or returns the active state makes the next cycle feel caused rather than rewound.
- **Reverse only what can reverse.** Ping-pong suits sways and breathing; it breaks impacts, emission and anything that reads as one-way. Build the turnaround and its exposures deliberately, with no doubled endpoint.

When a loop must be cut from a longer capture or generated clip, `badge_loop_audit.py --return-window late:0.35` searches a late window of playback time (not frame count, which differs when exposures differ) for the frames closest to the opening state, with their times and mismatch. Pixel closeness only proposes a cut: check motion direction, speed, trails and meaning around it before building the cycle.

## Diagnose a delivered loop

Inspect the real delivered file at its real timing, in its real surroundings:

1. Run `badge_loop_audit.py --media badge.gif` (on light and dark backgrounds by default). It reports each step's change including the wrap step, classifies the seam (repeated endpoint, pop, ordinary), lists holds and moving time, ranks the largest changes as focal events with their times, and computes total motion against the 5 s boundary.
2. Declare regions that must stay still with `--stable x,y,w,h`; any frame where they change fails. Declare only what the design holds still: the label during a value change, the value while an activity glyph loops. A sweep that crosses the whole badge leaves no stable region while it passes. Text that jitters while an activity glyph loops is a common defect.
3. Watch several cycles inside the real page, beside the neighbouring badges and text. Note when the recurring focal event lands relative to the reader's glance.
4. From what you see, choose: shorten, quieten later cycles, rephase so two loops do not spike together, stop after N plays, or replace the loop with a single transition.

## Reduce repetition cost

- Test a flourish at the repeat frequency it will really meet (every page view, every hover). If it delays the content or stops meaning anything by the third view, shorten it, make it optional, or show it only the first time, while keeping the functional feedback.
- Compare a task with and without the moving badge nearby. Missed information, re-reading or lost place means the motion interferes; quiet or pause it and keep only the task-relevant cue.
- Keep the text and value stable while any glyph loops.
- Vary a recurring unit on purpose (spacing, timing, a small detail) when repetition should build expectation, but keep the recognisable pattern.
- A wall of looping badges or tiles (a showcase grid) can be composed for roaming attention: stagger phases so they never pulse together, keep each loop locally clear, and check the whole field for accidental beats.

## Separate an entrance from an idle

For a mascot or widget with an entrance and an idle, split them into segments with explicit bounds, and match position, velocity and appearance at the handoff. Deliver them so the host can play the entrance once and the idle as intended (two files, a sprite sheet with segment ranges, or player segments), rather than one long loop that replays the entrance.

## Failure modes to catch

- A success check mark that spins forever.
- Text or a value that oscillates with an activity indicator.
- A numeric seam that passes while the rendered seam flickers, or a doubled first frame.
- Pause that stops CSS while SMIL or a script-driven effect continues.
- "New" emphasis that replays on every page load or remount.
- A clock or age label driven by animation frames.

## Completion checks

- [ ] Play policy matches meaning, total motion is under 5 s or controllable, and the end is a complete still.
- [ ] Emphasis decays from the event's real age, with defined revisit behaviour.
- [ ] Any loop's seam passes `badge_loop_audit.py` and was watched for several cycles in context.
- [ ] Stable regions stay stable; repetition cost was tested at real frequency.
