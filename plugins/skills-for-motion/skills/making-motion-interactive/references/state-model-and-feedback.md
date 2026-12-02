# State Model and Feedback

> **Load when:** defining the states, events and ownership behind interactive motion; deciding what feedback each state gives and how much attention it asks for; walking a task through its states; timing an action with a tell, a contact and a recovery; or finding why an interface's motion contradicts what the system knows.

Interactive motion is a view of a state machine. Decide the machine first, then decide what each state looks like and how the change between states reads.

## 1. Model the states before the motion

List the stable states (the interface can rest there), the transient states (work or motion is in flight), the events (user, timer, network, sensor, operator), the guards (conditions that decide between transitions), and the side effects. Keep these apart: user intent, pending work, result, error, cancellation and unavailable. They can share a visual only when they mean the same thing to the person.

- **System truth is authoritative.** An animation finishing must not commit a state the operation has not reached. A success animation that starts before the request succeeds is a lie that the next frame has to correct.
- **One owner per property.** If two animation systems write the same transform, the result depends on timing. Name the owner of each animated property in each state; when several regions can be active at once (a drag and a scroll, an entrance and an idle loop), list them as concurrent regions and name the arbiter for any property both can write.
- **Optimistic against committed.** Show a provisional state as provisional (lighter, labelled, undoable) and replace it in place with the committed state, or revert it visibly.
- **A statechart is for complexity, not decoration.** Use nested states (a child inherits its parent's transitions) and concurrent regions when behaviour depends on more than one timeline. A hover animation does not need one.

Write the contract as JSON (`assets/interaction-state-contract.schema.json`) and run `python scripts/state_machine_lint.py state.json`. It reports unreachable states, dead ends, states that cannot return to a safe state, events with no declared outcome (a FAIL in a transient state), several transitions for one event with no guards, resources held (busy, focus trap, pointer capture) that some exit path never releases, properties written by two concurrent regions, and the shortest event sequence that reaches each state. Scenarios in the contract replay named sequences (a double press, cancel after error) and check where they end. Whether a transition should exist is still a design decision; the lint reports structure.

## 2. Decide what happens to an event that arrives mid-transition

Every transient state needs an outcome for every event. Choose one and write it down.

| Outcome | Use when | Check |
|---|---|---|
| Ignore | The event adds nothing (a second press while disabled) | The control looks disabled |
| Queue | Order matters and each event has meaning (steps in a wizard) | The queue is bounded and visible |
| Coalesce | Only the latest matters (pointer moves, resize) | Stale intermediate states never commit |
| Reverse | The event negates the one in flight (close during open) | Reversal starts from the displayed value |
| Retarget | A new destination replaces the old (see `interruption-reversal-and-retargeting.md`) | Position and velocity carry over |
| Supersede | A later request invalidates an earlier async result | The older result cannot commit |

Focus, pointer capture, dialog ownership and the busy state must end correctly when a transition is cancelled or fails. The lint's held-resource check is aimed at exactly that.

## 3. Walk the task through every state

Pick a real task and stand at each state, including interruption and recovery, not only the ends. At each, ask: can the person see what they can do next, connect it to their goal, and understand what their last action did? A well-eased change can still hide what happened or what to do. Walk the unhappy states too: failure, cancellation, offline, empty, slow. Record each place where the answer is no as a testable failure ("on the third step the primary action is covered while the panel settles") and re-walk after the fix. When there is time to watch people, a first-action test with someone unfamiliar (`evaluation-experiments-and-measures.md`) finds what a designer's walk-through misses; walk it yourself first to clear the obvious failures, and use a heuristic inspection when the sequence is too early to walk.

## 4. Map visible stages against what the service does

For a process that crosses systems (payment, upload, approval, generation), draw two lanes: what the person can see, and what the service actually does (actions, dependencies, handoffs). At each touchpoint mark whether the change is observable, delayed, recoverable or invisible. Time the visible sequence from that map. Feedback must not imply a backend step that has not happened, and an invisible delay needs a visible holding state instead of a silent gap. Do not invent success for a step you cannot observe. For a process inside one system, the state model above is enough; add lanes for support processes and third parties when more than one team or service owns the steps.

## 5. Choose how much attention each state asks for

Decide, per state, whether the update is noticed in passing (a count ticking, a dot appearing) or demands attention (a failure needing action). Peripheral updates are small, slow and brief. Urgent ones get position, contrast and a clear route to act. Provide escalation: a quiet status that becomes important must become noticeable, and an inspection path (what is this, what do I do) must exist. The same message must arrive when a channel (sound, haptics, motion, colour) is off or unavailable.

- **Reduce the competitor before raising the focus.** When two cues compete, lower the unnecessary prominence of the competing one (size, contrast, colour, isolation, timing) before escalating the intended one, keeping supporting information legible and accessible.
- **One cue per distinction.** Give each distinction the person must detect its own visual feature, then test whether irrelevant variation in another channel interferes with finding it. Reinforcing one meaning through several cues is fine; encoding two independent quantities in channels that interact is not. Test combinations of features, not single-feature pop-out alone.
- **Haptics** map to a job (confirmation, warning), are calibrated in timing, intensity, duration and repeat on the actual actuator, are compared with and without, can be turned off, and have a visual equivalent. **Speech** interaction needs visible listening, interpreting, responding and correcting states, a way to correct, and an alternative input path.

## 6. Check the change is noticed and related to the one before

Change blindness is real: a state change during a blink, a scroll or a simultaneous change elsewhere can be missed. Compare a cut, an animated correspondence that keeps the same object, and a non-motion cue (a persistent highlight). Test with people performing a task, not with a prompt asking whether they noticed. Keep object identity when the same thing changes; signal replacement when it is a new thing. More intermediate frames do not guarantee comprehension, and simultaneous changes can still hide the important one. When people miss it, keep the changed thing marked until it has been looked at, move the change out of the scroll or the simultaneous change so it happens alone, or give it a cue in another channel, and test again with the task.

## 7. Time an action as startup, active and recovery

For an interactive action (a strike, a throw, a swipe commit, a game verb), define three windows and align every cue to them: the visible tell (startup), the contact or effect window (active), and the return to control (recovery). The hit region, the input response and the secondary feedback must match the real mechanical state, not a prettier moment.

- Count windows in simulation steps or a fixed frame rate, so a 60 Hz and a 144 Hz display agree on when contact is possible. Check it by running the action at two refresh rates, or two fixed steps, and logging the step at which contact opens and closes: the logs must match.
- Size the tell to the action: enough to be read in time to react, no more. Omitting it, reversing it or repeating a false tell is a choice that must be intended.
- A short hold at a decisive contact (hit stop) is a choice about what pauses: the subject, the camera, effects, clocks, sound. Compare the event with and without it for perceived force and responsiveness, and decide how the scene resumes.
- Never flash, rumble or signal an effect that did not happen.

## 8. Build interactive narrative around action and information

For a beat in an interactive story, define the available action, its visible consequence, and what the participant knows when choosing. Vary action intensity and observation or rest on purpose. Separate a meaningful branch or an expressive choice from a promised consequence the system never delivers; a reconverging branch or a passive scene can be intended if its role is legible. When a choice promises a consequence the system does not deliver, either deliver a visible difference later (a changed line, object or state the participant can trace to the choice) or stop presenting it as consequential; check by asking participants after a session which choices they think mattered and comparing their answers with what actually branched.

## 9. Trace feedback loops inside the interface

A change that triggers its own cause (a resize observer that changes layout that triggers the observer; an animation that moves a trigger that restarts the animation) needs a loop trace: list the chain of influences, mark each delay, mark whether each link reinforces or corrects, and test an intervention where the chain enters the loop. Distinguish a true loop from a downstream bottleneck or an unrelated repeated symptom. The state machine's concurrent regions make such loops visible as two writers.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Success shows, then an error replaces it | Animation drives state | Commit on the operation, animate the result |
| Control still disabled after cancel | Busy held on one exit path | Lint held resources; release on every path |
| Two animations fight, element jitters | Two writers on one property | Name one owner |
| Rapid presses desync the visual | No outcome for the event mid-transition | Add ignore, queue or coalesce |
| Alert is missed, or constant noise | Wrong attention level | Choose level, add escalation |
| Hit lands before the tell or after the visual ends | Windows not aligned to simulation time | Count in steps and align cues |
| Layout jitters on resize | Feedback loop | Trace it and break it where it enters |

## Completion checks

- [ ] States, events, guards, owners and held resources are explicit, and the lint has no FAIL.
- [ ] Every transient state has an outcome for every event, with a reason.
- [ ] The task was walked at every state, including failure and recovery.
- [ ] Visible stages are mapped against service actions; nothing implies an unobserved step.
- [ ] Each update has an attention level, an escalation path and a channel-off fallback.
- [ ] Timed actions use simulation time and match tell, contact and recovery to the mechanics.
