# Interactive and Stateful Performance

> **Load when:** a character, mascot, creature or performative object responds to live input, gameplay state, interruption, branching choice or repeated interaction.

## Author a performance state model before clips

Define the meaningful states the audience or player can perceive, then define the guarded transitions between them. A folder of animations is not a performance system until the runtime knows when each state owns the character and what happens when intent changes mid-action.

For each state, record:

- the character's objective or attitude;
- the stable pose or ongoing behaviour, if any;
- inputs/events that may interrupt it;
- transitions that may reverse or retarget;
- actions that must complete for semantic or mechanical reasons;
- visual values and side effects the state owns;
- the valid recovery state after cancellation or failure.

Use nested or concurrent regions only when the character genuinely has independent layers of state, such as locomotion plus upper-body action. Do not let separate animation tracks invent contradictory body ownership.

## Align performance windows with mechanical windows

For interactive action, distinguish startup, active/contact and recovery. The visual tell, collision/hit region, input response and secondary feedback must refer to the same mechanical phase.

A fast display does not change the underlying simulation/action time. Express windows in an authoritative timebase or simulation clock, then derive display frames. When frame rate changes, the action should retain the same mechanical meaning rather than gaining or losing active time.

Protect immediate feedback. A decorative anticipation or flourish must not delay acknowledgement of an input that should feel direct. Long performed response can follow after control acknowledgement when that sequencing is intentional.
## Preserve acting through interruption and retargeting

At an interruption, preserve the state that matters to the performance: position, velocity, phase, contact, gaze target and current intention. Restarting a canned clip from its first frame can erase momentum or make the character appear to forget what just happened.

Choose the transition according to the relationship:

- **continuous retarget:** carry position/velocity into a new destination or controller;
- **contact-protected change:** keep the planted hand/foot while the rest of the body changes task;
- **performed cancellation:** let the character visibly abort and recover rather than snapping to idle;
- **atomic action:** finish a semantically irreversible or mechanically committed action before accepting another state;
- **hard cut:** use only when discontinuity itself is readable and intended.

Test rapid alternating input, cancellation near completion, re-entry during recovery, direction reversal and long frame gaps. A transition that only works from a clean idle state is not robust interactive acting.

## Keep interaction and character knowledge aligned

A player-visible choice needs a character response whose consequence the system can actually deliver. Separate flavour animation from consequential branching. Do not perform a promise of agency if every choice resolves identically and the difference matters to the experience.

For interactive narrative beats, identify what the participant knows at the decision point, what action is available, what the character can visibly respond to, and what state changes afterward. Use observation/rest intervals when constant action would prevent the player from reading the consequence.

When a character reacts to uncertain service or system state, do not animate success before the authoritative state exists. Maintain a pending or ambiguous performance state where appropriate, then transition when the actual result is known.

## Preserve a coherent performance hierarchy

Concurrent systems need explicit ownership. Locomotion may own root travel while an upper-body action owns a hand target and facial performance owns gaze/phrase accents. Decide which layer wins when their constraints conflict.

Use additive or layered performance only when the combined pose remains physically and semantically coherent. Masking an upper-body clip does not guarantee shoulder, spine, balance or prop relations remain believable. Inspect the composite pose through the transition, not only each source clip.
## Evaluate the experience without confusing smoothness with success

When performance animation is meant to improve an interaction, name the observable outcome it should change. Possible signals include recognition of state, timing of response, successful action, error rate, perceived agency or understanding of consequence. Do not use animation smoothness or preference alone as evidence that the interaction became better.

Compare the performance with the competing motion reduced or removed when attention interference is suspected. A highly animated character can pull attention away from controls, captions or state feedback even when each individual motion is attractive.

## Failure signatures and recovery

- **Clip pop on interruption:** preserve current state/velocity/contact and retarget from there rather than restarting the new clip.
- **Character acts before system state is known:** add a pending/uncertain performance state and bind the decisive response to authoritative state.
- **Active hit window drifts with FPS:** derive display frames from an authoritative action timebase.
- **Layered clips twist the body:** resolve root/spine/prop ownership and rebuild the combined pose relationship.
- **Player choice has no visible consequence:** either create a real state difference or stop performing the choice as consequential.
- **Character response blocks control:** separate immediate acknowledgement from optional flourish and shorten/reduce the latter.
- **Repeated input accumulates energy or offset:** test cancellation/re-entry paths and reset only the state that should be reset.

## Deterministic aids

- `scripts/pose_timing_sheet.py` lays out authored keys and holds on a declared frame rate and reports each interval in frames and seconds. It has no model of states, transitions or input windows, so enter each startup, active and recovery window as a pose with `start_frame` and `end_frame` to get its frame counts, and compare them with the simulation clock yourself.
- `scripts/pose_motion_metrics.py` can locate kinematic discontinuities introduced by a state transition.
- `scripts/contact_phase_audit.py` can expose contact drift during interactive transitions.
- `scripts/secondary_overlap.py` can estimate lead/lag between a primary action channel and a secondary response where that measurement answers a specific question.

## Completion checks

- [ ] Performance states and guarded transitions represent actual character intent and system state.
- [ ] Startup, active/contact and recovery windows share an authoritative timebase.
- [ ] Interruptions preserve the required position, velocity, phase, contact and intention.
- [ ] Concurrent animation layers have explicit transform/pose ownership.
- [ ] Player-visible choices produce only consequences the system can actually deliver.
- [ ] Performance is evaluated against its interaction outcome, not smoothness alone.
- [ ] Rapid input, cancellation, re-entry and reduced-motion behaviour have been considered where applicable.
## Allocate runtime fidelity by performance importance

When the runtime cannot afford full animation processing everywhere, reduce work according to perceptual and performance role rather than distance alone. Protect the components that carry the current action, contact, gaze, facial read or player feedback. Background characters, hidden joints and low-salience secondary systems can use cheaper update rates, simplified rigs or reduced simulation when the resulting motion remains coherent.

Check transitions between fidelity levels. A cheaper representation must not shift a planted contact, reset phase, change character state or create a visible pose pop when it becomes important again. Preserve the authoritative performance state even when its presentation is simplified.
