# Show Control and Live Playback

> **Load when:** building or running live motion that people trigger or other systems drive: shows, installations, kiosks, presentations, broadcast graphics, media-server cues, operator-triggered playback, or any playback that has to survive a failure while it is running.

Live playback differs from an authored timeline in one way that decides everything else: more than one thing is in charge. An operator, a timecode source, an audio track, a network message and a device's own clock can each claim to know what happens next. Control is the set of rules that decides who wins, what happens when they disagree, and how the system gets back to a known state when something stops answering.

## 1. Choose one authority for time

Name the single source of show time before writing a cue. Everything else follows it or is declared as a deliberate exception.

| Authority | Use when | What it costs |
|---|---|---|
| Timecode (LTC, MTC, network timecode) | Several devices must stay frame-aligned | A source that can fail, jump or reset; every follower needs a lock and a lost-lock policy |
| Audio position | Sound is the master and picture follows it | Picture must absorb audio device latency and buffer changes; picture-only restarts lose sync |
| Server or network clock (PTP, NTP) | Many displays on a network | Clock accuracy limits the tolerance you can promise; NTP alone is rarely frame-accurate |
| Operator GO | Sequence is paced by a person | No shared position: late, early and double presses are normal and must be designed |
| Local free-running clock | A single self-contained player | Drift accumulates with no correction |

Write down the tolerance (how many milliseconds of offset between devices the show allows) and check it against the real devices. Device latency spread plus jitter must sit inside the tolerance, or each device needs its own compensation offset, measured, never assumed. A clock that runs 20 ppm fast drifts 72 ms over an hour; compare that with the tolerance and add resync points (positions where followers hard-jump to the authority, or slew toward it) until the longest span between resyncs keeps the drift inside the tolerance. `scripts/show_control_state_lint.py` computes this per contract.

Timecode at 29.97 frames per second is drop-frame, written with a semicolon (`01:00:00;00`). It drops frame numbers, not frames, to stay aligned with the wall clock: `01:00:00;00` is 107,892 frames, 3,599.9964 s. Treating it as non-drop moves a cue by 3.6 s an hour. Enter cue times in the contract as timecode strings and let the script convert.

## 2. Write the cue list

A cue is a named change of show state at a position or on a trigger. Use names, not raw frame numbers, so the structure survives a re-cut.

Each cue states: its id, the state it moves from and to, its trigger (timecode, operator, external), its priority, the device it drives, its duration, its retrigger policy, its early and late policy, whether its state is re-established after a jump or restart (chase), and whether it is a recovery point. Two cues at one instant on one device need different priorities; equal priority is a contract error, not a race to be left to chance.

## 3. Decide early, late and repeated triggers on purpose

Every triggered cue will be pressed too early, too late and twice. Choose the response per cue.

| Event | Options | Choose by |
|---|---|---|
| Early | ignore, hold until its time, fire now | A cue that would show something unfinished: hold or ignore. A cue the operator owns: fire |
| Late | skip, catch up (run quickly), chase (set the state it would have set), fire as authored | State-setting cues: chase. One-shot flourishes whose moment has passed: skip |
| Repeated | ignore, restart, toggle, queue | Anything an external system or an unreliable network can send twice must be idempotent or ignore repeats |

An idempotent cue produces the same state however many times it is applied. Make external-trigger cues idempotent, and ignore repeats on cues that start a one-time effect.

## 4. Recovery points and chase

A recovery point is a position at which every layer's state is fully set, so playback can resume there without replaying what came before. Mark them, and keep the longest stretch without one within what the audience will tolerate waiting through.

When playback resumes (after a jump, a lost device or a restart) the engine re-establishes state by chasing: it finds the latest recovery point at or before the resume position and reapplies every state-setting cue since. A cue that must not be chased (a sound effect, a one-time trigger) is marked so. Choose the reconnect policy deliberately:

- resync to the clock: jump to the authority's position and chase; the picture is correct, and some of what was missed is lost;
- restart from the recovery point: rewind and replay from there; nothing is skipped, but the playhead is now behind the authority, which is wrong when other devices follow that authority;
- wait for the operator: safest when a wrong resume is worse than a pause.

## 5. Detect failure and hold safely

Every device and the clock needs a way to be declared lost. Give each device a heartbeat timeout; detection time is that timeout, and it is part of how long the audience sees a fault. Then say what the show does:

- hold: freeze at the current state and wait;
- go to the safe state: a designed visual that is correct to leave on screen indefinitely (a slate, a held still, a quiet loop), reached within a stated time of detection;
- continue: only when the lost device is not essential.

The safe state is designed like any other state, and it must be reachable from every state: by a cue, or by an operator reset. A contract with no path to it fails the lint. Clock loss needs its own policy: hold the playhead, free-run on the local clock (and accept its drift), or go to the safe state. When the clock returns, compare the offset with the tolerance and resync (hard or slew) if it is over.

A restart of the playback process loses state. Decide whether it comes back at the start, at the last recovery point, or waits, and test it.

## 6. Design the operator's surface

- Show current cue, next cue, armed state, hold and override state, clock status and every device's health at a glance.
- Every control gives visible confirmation that it took effect; a button that does nothing visible is pressed again.
- Takeover pauses automation; release returns to it and chases the state the timeline says should be showing. A takeover with no release leaves automation in an unknown state.
- Reset goes to the safe state and clears what a wrong state could carry forward. Destructive or irreversible controls need a second action and must not sit beside frequent ones.
- Do not bind hidden commands to ambiguous controls.

## 7. Rehearse the failures, then run them on the hardware

1. Write the contract (`assets/live-show-control.schema.json`) and run `python scripts/show_control_state_lint.py show.json`. Fix each FAIL: ambiguous simultaneous cues, a missing safe state, no path to it, an external cue that can fire twice.
2. Add a rehearsal case for each failure class: duplicate trigger, skipped cue, late cue, early cue, restart, clock jump, device loss, takeover. Run `python scripts/show_cue_rehearsal.py show.json` (or `--case "name"`). Read the timeline, the time to the safe state, any sync error after recovery, and the recovery plan (recovery point, cues to chase).
3. Rehearse the same cases on the actual playback and display hardware. Measure latency and jitter from real logs with `scripts/latency_budget.py`. The simulator models the control logic and its stated policies; it does not know about display latency, buffering, audio device delay or a network's real behaviour.

Keep a log of real cue events if a fault will need diagnosis afterwards.

## 8. Where other work meets the show

- **Sound:** decide whether audio or timecode is the master. If audio is, picture follows its reported position, and an audio buffer change shifts the offset. Time cues to the heard beat, not the file position, after measuring output latency.
- **Camera and spatial state:** a jump or reconnect must restore camera position, tracking and scene state, not only the visible cue. Chase them as state.
- **Authored meaning:** a cue is a story or brand beat. When it is skipped, chased or repeated, check that what shows still means what the cue meant, not only that the state matches.
- **Procedural, simulated or generated output:** expose the seed, version and state each cue starts from, so a chase or restart reproduces the same output. Rehearse across seeds when randomness decides what appears, and keep the seed in the log.
- **Access:** keep state, control and recovery perceivable: the operator and the audience must be able to tell a fault from a pause, and a safe state must still communicate.
- **Presentations and learner-controlled sequences:** build the advance sequence around the spoken explanation and the person in control. Order diagrams, labels and emphasis to the point being made; let the presenter or learner step, pause and replay; rehearse the actual advance on the intended display; provide a static version for hosts that cannot play the motion.
- **Installations driven by the environment** (weather, light, people, wind): test the driver over its operating range and on loss of the driver; decide what stays controllable and what is allowed to vary.
- **Long-running generative shows:** structure time in phrases and space in tagged groups so many elements do not drift into accidental synchrony, and keep a phrase boundary available as a recovery point.
- **Holding an open ending:** when a scene ends on a deliberate question or movement waiting for the next trigger, make the hold a named state with its own recovery behaviour, not an absence of motion.
- **Venue and surface:** judge hierarchy, scale and legibility from the real viewing positions on the real surface in the real light. Enlarge, raise the contrast of or move any information the physical presentation loses, then judge again from the same positions. Where content maps onto physical surfaces, survey the surface and outputs, set the content-to-surface mapping, calibrate warp and blend and version them, and keep the calibration assumptions so the mapped result can be rebuilt.

## 9. Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Show drifts apart over an hour | Free-running clocks, no resync | Add resync points; lint reports the drift |
| A cue fires twice and doubles an effect | Retrigger policy missing, non-idempotent cue | Make it idempotent or ignore repeats |
| After a reconnect the wrong state shows | Cue not marked chase, no recovery point near | Mark chase; add a recovery point |
| Operator cannot tell if a button worked | No visible feedback | Add confirmation per control |
| After takeover automation never resumes | No release or chase | Add release that chases to the timeline state |
| Safe state unreachable | No cue or reset leads to it | Add a reset control and a cue path |
| Playback behind other devices after a restart | Restart from recovery point under an external authority | Resync to the clock instead |
| Output frozen and nobody knows | No heartbeat, no fault indicator | Add timeouts and a visible fault state |

## Completion checks

- [ ] One clock authority, a tolerance, the drift over the longest resync span, and per-device offsets are stated and measured.
- [ ] Every triggered cue has retrigger, early and late behaviour; external cues are idempotent.
- [ ] Recovery points are spaced within the audience's tolerance and chase behaviour is defined.
- [ ] Failure detection time, the safe state, and a path to it from every state exist.
- [ ] Operator controls give visible feedback; takeover has a release that chases.
- [ ] Every failure class was rehearsed in the simulator and on the real hardware, and anything not run is marked NOT RUN.
