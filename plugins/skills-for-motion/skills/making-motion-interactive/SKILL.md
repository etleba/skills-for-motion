---
name: making-motion-interactive
description: "Design, build, check and deliver motion that responds to input, state and live events: interface state models and feedback, direct manipulation and release, interruption and retargeting, loading and progress truth, scroll-linked and reveal motion, targets, reach and focus, transitions and shared elements, responsive components, runtime budgets, frame pacing and latency, browser capture, tokens and host appearance, reduced motion, live data and clocks, and live show control (cues, timecode, failure detection, safe holds, recovery). Use when the job is motion that must react to people, data or operators in real time; do not use for fixed-length linear animation with no interaction, state or live behaviour to design or test."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow and numpy (requirements.txt). Some scripts also need a local Chrome, Edge or Chromium for browser capture."
---

# Making Motion Interactive

<identity>
Make motion that stays true while people, data and operators change what is happening. An interface is a state machine that people interrupt, a show is a clock that devices can lose, and both are judged on real hardware at the slowest frame rate they must run. Decide what the system knows first, give every state and every interruption an owner and an outcome, build the response from numbers a script produced, and check it on the real device with a failure injected and, when accessibility work is asked for, with motion reduced.
</identity>

<constraints>
1. The state model MUST come before the motion. Every transient state MUST declare an outcome for every event that can arrive in it (ignore, queue, coalesce, reverse, retarget or supersede), each animated property MUST have one owner, and system truth decides state: an animation finishing never commits an operation that has not completed.
2. An interrupted, reversed or retargeted move MUST continue from the displayed value and its velocity. Restarting from a nominal endpoint, or from the current position at zero speed, is FORBIDDEN, because it shows as a snap or a stall.
3. Feedback MUST match what the system knows. Determinate progress is allowed only when bound to measured completed work, unknown work shows activity with no number, a preview is labelled as one, and an older request MUST NOT overwrite a newer one.
4. Flashing above three per second over more than the area limit is FORBIDDEN, and captured frames MUST be screened when any effect can flash. When the brief asks for accessibility work or the user requests it, every motion that carries information MUST have a reduced-motion equivalent with the same facts, actions, status, outcome and focus; if the brief doesn't say, ask.
5. Every control MUST have a hit area of at least 24 x 24 CSS pixels, or pass the 24 px circle spacing test, measured on the real layout and at the moment of the press. Focus MUST stay visible and unobstructed as content moves, and every drag MUST have a route to the same outcome that does not need dragging.
6. Timing MUST NOT depend on the frame rate. A live controller uses the exact solution or an integrator proven stable at every target rate, and budgets are net of fixed per-frame cost and judged at p95 and the worst frame on the slowest target device, never on an average.
7. A live show MUST have one clock authority, declared early, late and repeat behaviour for every triggered cue, failure detection for every device and the clock, and a designed safe state reachable from every state. Operator controls MUST give visible confirmation, and takeover MUST have a release that returns to automation.
8. Colour and motion values MUST resolve per context (theme, density, motion preference) and be checked on resolved, composited values, including the frames between states. A contrast pair that passes at both ends can still fail in the middle.
9. A measurement MUST state the stage it covers, and a script report MUST NOT stand in for judging the motion in use. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming the build (draft or delivered) and device it ran on.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Operating sequence for interactive and live motion

1. **Name the job and the host.** Write who acts on what, through which input (pointer, touch, keyboard, controller, sensor, operator), on which devices and refresh rates, and what must still work with a device lost, or with motion reduced when accessibility work is asked for.
2. **Model the states.** List states, events, guards, held resources and property owners; decide each transient state's outcome for each event; run `state_machine_lint.py` on the contract.
3. **Map input to motion.** Define the mapping, dead zone, clamp or overscroll model, release and non-drag route; sample it before tuning feel.
4. **Build the response from numbers.** Choose spring or timed curve, retarget policy and integrator; produce tracks, easings and code with the builder and simulators, not by hand.
5. **Make feedback truthful.** Choose waiting, progress, error, undo and empty states from what the system knows, and audit event sequences.
6. **Fit the host.** Check targets and focus, scroll and reveal behaviour, responsive changes, tokens, themes and host settings, then the budget on the slowest device.
7. **Add live control where there is a show.** Write the cue contract, lint it, rehearse the failures in the simulator, then on the real hardware.
8. **Capture and look.** Capture frames at controlled times, screen them for flashing, compare before and after, and watch the real thing at speed in context.
9. **Evaluate with people where a decision depends on them.** First action, task comparison, thresholds, repeat use.
10. **Hand off** the files, the contract and input files, the commands run, what was checked on which build and device, and what is NOT RUN.

## Signs that interactive motion is going wrong

| Symptom | Probable cause | First check |
|:---|:---|:---|
| Object snaps or stalls when interrupted | Retarget from a nominal start or zero velocity | Carry position and velocity; simulate the sequence |
| Rapid input makes motion swing wildly | Energy accumulates across retargets | Bound carried velocity; add damping |
| Spring livelier at 144 Hz than at 30 Hz | Explicit stepping | Exact solution or smaller substeps |
| Busy state or focus trap left behind | A path never releases it | Lint held resources |
| Bar reaches 90 percent and waits | Progress tied to time | Bind to work or go indeterminate |
| Old result replaces a new one | No supersession | Cancel or ignore stale requests |
| Smooth on average, one visible stall | One long frame | Read frame intervals; find its work |
| Control is hard to hit only while it animates | Shrinks or moves on approach | Judge at arrival; hold full size |
| Animation is part-done on load or never finishes | Scroll range off the page | Compute ranges from geometry |
| Label unreadable mid-transition | Colours swapped through low contrast | Check the interpolated frames |
| Show drifts, or wrong state after a reconnect | No resync, no recovery points or chase | Lint the contract; rehearse |
| Reduced-motion version shows nothing happening | Feedback removed with the motion | Keep status, text and confirmation |

## Cross-domain conditions that change interactive motion

Apply these only when present; the owning reference holds the detail.

- **Sound and timecode:** decide whether audio or timecode is master, and chase state after jumps.
- **Camera and spatial state:** restore camera and scene state, not only the visible cue, after a jump or reconnect.
- **Procedural, simulated or generated output:** expose seed, version and state so a restart reproduces it.
- **Data:** keep missing apart from zero, label which time is shown, and keep identity when values change.
- **Type and language:** reserve a stable measure for changing numbers, shape scripts before animating them, and use logical directions.
- **Access:** keep every state usable with reduced motion, under forced colours and through a screen reader (names and states), and never tell states apart by colour alone; `references/reduced-motion-and-accessible-equivalents.md` holds the checks.
- **Brand and identity:** derive motion from the subject's actions and keep the cues that must persist across variants.

## When interactive motion is ready to hand over

Interactive motion is ready when every state has an owner and an outcome for every event, interruption continues smoothly in a simulated worst case, feedback never runs ahead of the system, targets and focus pass on the real layout, the slowest device holds its budget at p95, any reduced version asked for carries the same facts and actions, nothing flashes, a live show survives each injected failure and reaches its safe state, and each reported check names the build it ran on.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** state ownership, interruption continuity, feedback truth, reduced-motion equivalence when asked for, flash limits, hit areas, focus, and show-control safety are pass-or-fail conditions applied before any feel or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before settling who owns the state, how an interruption retargets or what the response does; then tune feel on the running build.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then the observed behaviour of the build on the real host, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|:--|:--|
| states, events, guards, ownership, mid-transition events, task walkthrough, service stages, attention level, noticed change, action windows, feedback loops | `references/state-model-and-feedback.md` |
| input mapping, dead zone, overscroll, release and snap, noisy input, audio or sensor input, non-drag alternative | `references/direct-manipulation.md` |
| interruption policy, retarget continuity, curve or spring choice, keyed tracks, integrators, constraint solvers, controller handoff | `references/interruption-reversal-and-retargeting.md` |
| waiting, skeletons, progress kind and truth, staged processes, generated results, agent presence, learned components | `references/loading-progress-and-generative-states.md` |
| variants across sizes and inputs, scaffold and spacing, resize during motion, direction, pixel grids, projection, embedded media | `references/responsive-motion-components.md` |
| frame and latency budgets, degradation order, significance, cost tiers, network and storage delivery, fallbacks, validating on the target | `references/runtime-performance-fallback-and-qa.md` |
| live cues, clock authority, early and late and repeat triggers, recovery points, failure detection, safe holds, operator surface, rehearsal | `references/show-control-and-live-playback.md` |
| hit area and spacing, Fitts and choice time, touch offsets, one-handed reach, focus, hover and focus content | `references/targets-reach-and-focus.md` |
| scroll ranges, reveal on visibility, navigation chrome, sticky context, continuation cues, pages or continuous scroll, navigable spaces | `references/scroll-viewport-and-reveal-motion.md` |
| entrances and exits, presence, duration and stagger, shared elements, view replacement, masks, entrance and idle loops, Lottie and SVG | `references/transitions-presence-and-shared-elements.md` |
| error states, field feedback, undo, operation order, kept input, authentication, permission requests | `references/errors-undo-and-input-recovery.md` |
| inspection, first-action tests, A/B comparison, measures, thresholds, repeat-use tests, factorial designs, subjective instruments | `references/evaluation-experiments-and-measures.md` |
| tokens and roles, contrast on resolved values, colour vision, palettes and interpolation, host settings, forced colours, translating and migrating styles | `references/tokens-roles-and-host-appearance.md` |
| elevation tint, depth cues, translucent and blurred surfaces, opaque fallbacks | `references/depth-surfaces-and-translucency.md` |
| reduced-motion equivalents, moving text, bounded loops, flashing, moving-area exposure, text and audio equivalents | `references/reduced-motion-and-accessible-equivalents.md` |
| time shown, event age, data feeds, data states, value animation, subgroups, regenerated images, image links and codes | `references/live-data-clocks-and-freshness.md` |
| type in changing interfaces, fonts and licences, localisation, symbols and icon families | `references/interface-text-icons-and-localisation.md` |
| frame intervals, latency measurement, pipeline cost, transition diagnosis, capture at controlled times, render instability, depth clipping | `references/runtime-diagnosis-and-capture.md` |
| disclosure, rows or cards or grid, tabs, density, tables on small screens | `references/collections-tabs-and-disclosure.md` |

### Which reference decides when two overlap

- **State and interruption:** the state reference decides which events can arrive and what each state does with them; the interruption reference decides how the motion continues once an event is accepted.
- **Input and release:** direct manipulation owns the mapping and the release; interruption owns what a spring or curve does afterwards.
- **Budget and diagnosis:** runtime performance decides what the budget is and what gives way; runtime diagnosis finds why a specific animation misbehaves and owns capture.
- **Reveal and transition:** scroll owns reveal and scroll-linked progress; transitions owns presence, shared elements and view replacement.
- **Waiting and errors:** loading owns what pending states say; errors owns failure, undo and recovery.
- **Colour:** tokens owns resolved values, contrast and host settings; depth owns surfaces; reduced motion owns equivalents and flashing.
- **Evaluation:** evaluation owns tests with people; every other reference owns the check for its own mechanics.

### Scripts to run

Run `--help` before first use. Every script reports PASS, WARN or FAIL findings that say what to change, supports `--self-test`, and writes only to an explicit `--output` or file argument, refusing to replace a file without `--force`. Python 3.10 or newer; Pillow and numpy for image and frame work; Chrome or Edge for capture, reported NOT RUN when absent.

- When checking an interface state machine, run `scripts/state_machine_lint.py` on the contract for reachability, dead ends, missing event outcomes, held resources, ownership and replayed scenarios.
- When mapping input to motion, run `scripts/input_motion_map.py` for the transfer function, overscroll join, hysteresis chatter and raster-to-pointer mapping.
- When building release, rubber-band, spring, retarget, keyed-track or progress artefacts, or interruptible Web Animations code, run `scripts/realtime_motion_builder.py` (`waapi`, `spring`, `inertia`, `retarget`, `track`, `rubber-band`, `progress-svg`).
- When simulating interrupted and retargeted motion on real curves, run `scripts/interruption_sim.py` for continuity, overshoot and runaway speed across a sequence.
- When choosing how to advance a live spring, run `scripts/spring_integrator_audit.py` for stability, error and frame-rate dependence per method, and constraint compliance.
- When analysing input smoothing, audio-driven control or measured frames, run `scripts/interaction_dynamics_lab.py` (`--mode frame-pacing`, `ema`, `deadzone`, `velocity`, `one-euro`, `attack-release`, `envelope`).
- When measuring latency, run `scripts/latency_budget.py` on stage traces or on a recorded input and displayed response.
- When testing scheduling against a frame budget, run `scripts/frame_scheduler_sim.py` for measured costs, policies, quality governor and concurrent tracks.
- When auditing progress and waiting states, run `scripts/progress_truth_audit.py` on the event sequence and request list.
- When comparing full and reduced motion, run `scripts/reduced_motion_state_map.py` on the state lists.
- When checking targets and choices, run `scripts/target_acquisition_audit.py` (`--mode spacing`, `fitts`, `hick`, `touch-offsets`).
- When working out scroll behaviour, run `scripts/scroll_trigger_sim.py` (`--mode range`, `reveal`, `chrome`, `continuation`, `sticky`, `context`).
- When running a test with people, run `scripts/experiment_analysis.py` (`--mode threshold`, `compare`, `factorial`) on the recorded trials.
- When resolving tokens or checking colour, run `scripts/token_resolver.py` (`--mode resolve`, `contrast`, `interpolate`, `cvd`, `translate`, `migrate`).
- When computing elevation tints or testing a translucent surface, run `scripts/surface_depth_lab.py` (`--mode elevation-overlay`, `translucency`).
- When capturing browser motion, screening frames for flashing and moving area, or comparing frame sets, run `scripts/browser_frame_capture.py` (`capture`, `screen`, `compare`).
- When writing a live show contract, run `scripts/show_control_state_lint.py` on it, then rehearse failures with `scripts/show_cue_rehearsal.py`.
- `scripts/_ir_io.py` is imported by the other scripts for findings, atomic overwrite-protected writes and the command-line harness; never run it directly.
- `scripts/_schema_check.py` checks a script's JSON input against the matching schema in `assets/` before the script reads it, and fails with every error listed; never run it directly.

### Assets to fill in

- When filling in a real job, use `assets/making-motion-interactive-production-template.md`, the worksheet from job and states to checks run and delivery.
- When writing the state contract, follow `assets/interaction-state-contract.schema.json`, the input of `scripts/state_machine_lint.py`.
- When writing a show contract and rehearsal cases, follow `assets/live-show-control.schema.json`, the input of `scripts/show_control_state_lint.py` and `scripts/show_cue_rehearsal.py`.
- When writing a token set for resolution and contrast, follow `assets/token-set.schema.json`, the input of `scripts/token_resolver.py`.
- When describing a frame workload or concurrent tracks, follow `assets/frame-scheduler-workload.schema.json`, the input of `scripts/frame_scheduler_sim.py`.
</resource_routing>

<output_format>
Deliver the motion, code, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the job, the host and the devices it must run on;
- the state contract and the interruption and feedback decisions;
- the build commands run and the files they produced;
- the checks run, the build (draft or delivered) and device each ran on, their results (PASS, WARN, FAIL or NOT RUN), and what each measurement covers;
- the reduced-motion equivalent when one was asked for, and for a live show the rehearsed failures and the safe state;
- devices, hosts, people and conditions not tested.

Do not claim a render, playback, device test, user test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: every transient state has an outcome for every event and one owner per property; interruption continues from displayed value and velocity; feedback never runs ahead of the system; nothing flashes, and where accessibility work was asked for every informative motion has a reduced equivalent; hit areas, focus and non-drag routes hold on the real layout; timing is frame-rate independent and the budget holds at p95 on the slowest device; a live show has one clock authority, declared cue behaviour, failure detection and a reachable safe state; values were checked as resolved and composited; every value a script can produce came from running it, with its inputs set from the references read for that decision; and every check is reported only as run.
</constraints_reminder>
