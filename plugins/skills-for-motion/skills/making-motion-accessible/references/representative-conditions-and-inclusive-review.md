# Representative Conditions and Inclusive Review

> **Load when:** a review has to be planned, run or reported across motion preferences, devices, input modes, light, language and ability; when scenarios, task walk-throughs, first-action observation, behavioural comparisons or tests of an instructional animation are needed; or when automated checks, expert review and evidence from people must be reported apart.

## Choose conditions from failure risk

Pick the conditions most likely to exclude someone from this delivery surface: reduced motion, high zoom, a small viewport, long localised copy, keyboard and switch input, muted audio, high and low contrast, forced colours, a slow device, and persistent or repeated motion. Do not try every configuration. Test combinations where they interact, for example reduced motion with a resize, or long localised text on a small viewport. Test the transition into and out of an accessibility mode, not only a page that loads with the setting already on, and include error, cancel and fallback paths, because happy paths hide inaccessible failures.

A condition-to-check map for a web or motion deliverable:

| Condition | Run |
|---|---|
| flashing, strobing, bright-dark cuts | `flash_luminance_audit.py` on the delivered file |
| large-field motion, camera, parallax | `camera_motion_profile.py`, `motion_exposure_audit.py` |
| autoplay, loops, repeat | `motion_exposure_audit.py --plays 0`, `inclusive_motion_lab.py` |
| reduced motion | `inclusive_motion_builder.py compare`, `reduced_motion_audit.py`, `host_preference_lint.py`, `rendered_state_check.py page --modes default,reduced-motion` |
| contrast, colour vision | `contrast_check.py`, `cvd_simulate.py`, `recognition_stress_sheet.py` |
| forced colours, transparency, dark | `rendered_state_check.py page --modes forced-colors,reduced-transparency,dark` |
| zoom, reflow, text spacing, targets, focus | `rendered_state_check.py page --viewports 1280x800,320x640` |
| captions, description, text timing | `caption_text_timing.py` |
| keyboard, screen reader, switch, real devices | by hand: operate every state with the keyboard alone (focus order, visibility, no trap; see targets and text scaling); with a screen reader, check that each state change is announced once and that paused or reduced motion still says what changed; with switch or other single-input access, check that no action depends on timing; record NOT RUN unless done |

## Keep three kinds of evidence apart

- **Automated checks** measure bounds, flash patterns, timing, contrast, state completeness and media integrity.
- **Expert review** judges comprehension, comfort, reading quality, cultural interpretation and clarity from experience. It is not the same as evidence from people who use the work. When no representative-user evaluation was run, say so.
- **Evidence from people** is the only evidence of comprehension and comfort. State who took part, what they did and what they could not do.

A schema-complete accessibility record is not an inclusive review.

## Build scenarios from mismatches

An ability or environment mismatch is a design condition. The same constraint appears in permanent, temporary and situational forms: one arm, a cast, a hand holding a child; deafness, a silent library, a loud street; vestibular sensitivity, a moving vehicle, a headache. Write a concrete scenario for the mismatch the design might create (a silent venue, an occupied hand, an interrupted reading session, sensitivity to movement), prototype the alternative the scenario needs, and test it under the physical and attentional conditions that cause the mismatch. The operation is to change and test the design, not to produce demographic paperwork. Do not infer an emotional state or an ability from a label. Needs can conflict; an alternative that serves one need may not serve another, and "better for everyone" is a hypothesis, not a result. The alternative has failed when it works at a desk but not under the condition (a caption unreadable on a phone in a moving vehicle, a one-handed path that still needs a second hand at one step) or when it meets this need and breaks another: change it, or offer both forms and let the person choose, and test again under the same condition.

## Observe real tasks

- **Walk-through.** Take a real viewer or user task and, at each state, ask whether the person can recognise the next action, connect it to their goal and understand the feedback. Include interruption and recovery states, not only endpoints.
- **Heuristic inspection.** Check status visibility, familiar mappings, control and reversal, consistency, error prevention, recognition over recall, efficient repeat use, useful information and recoverable failures. Treat each suspected issue as a failure that can be tested under a concrete task and then check it in use. Several inspectors find more than one, and agreement or a checklist pass does not prove usability.
- **First action.** Ask an unfamiliar person to begin a concrete task and watch the first action, errors and recovery, instead of asking which element looks most prominent.
- **Controlled comparison.** Compare variants with task success, errors and time as well as any click measure. Control assignment, exposure, content and competing changes, and check the uncertainty before attributing a result to the motion change. Sample sizes and acceptance percentages from other studies are not thresholds.
- **Signals.** Turn the intended improvement into an observable signal and a meaningful measure, pair direct experience with what people actually did, and make sure the signal cannot reward a failure: extra viewing time can mean enjoyment, confusion or forced waiting.
- **Waiting time.** Compare perceived waiting by repeated timed alternatives under the real task. Keep actual latency, perceived duration and tolerance apart, find the noticeable or useful difference empirically, and treat any fixed percentage as a hypothesis.
- **Reactions over time.** Compare the first impression, the response after the real task and the response after repeated use. Control exposure, sample the intended moments and keep emotional ratings apart from task performance.
- **Instruction.** Test an instructional animation by asking the learner to predict, explain, tell apart or perform what it teaches. Use the mistaken relationship or sequence to revise cues, pacing, wording or representation, and test again.

## Viewing conditions

Try the work in representative ambient light, display brightness, viewing angle and display mode, keeping controlled colour proof apart from ordinary use. Look for lost saturation, veiling glare, white-point adaptation, dark smearing and changed apparent depth before touching the palette. Tablets in sunlight, projectors in a lit room and a phone at night each change what is visible.

## Stress the range

Probe the motion system above and below its normal magnitude and across compressed and extended time, then combine the dimensions that plausibly interact: more items at higher speed, longer copy in a shorter time, a longer session at a smaller size. Note the first function that is lost, the cost that becomes dominant and the usable range, and change the construction where the failure touches intended use. Use bounds that make sense for the domain instead of multiplying everything by a thousand.

## Report findings usefully

Record the condition, the observed failure, the affected information or action, the severity and the repair, not a generic accessibility score. Prefer upstream fixes that make the default design sturdier over a heap of special cases. Rerun the affected condition after each change, on the delivered file.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| tested only in the default mode on one desktop size | one ideal playback | pick conditions from risk, combine them |
| expert comfort judgement reported as user evidence | evidence kinds blurred | label each kind |
| a pass on the checklist is treated as usable | checklist stood in for the task | observe a real task |
| the reduced path was never used | manifest read, not exercised | run the real paths |
| a result credited to motion that never varied alone | uncontrolled comparison | control the variable |

## Completion checks

- [ ] Conditions were chosen from the risks of this delivery surface, including a few combinations.
- [ ] Real alternate, error and fallback paths were exercised, and mode changes tried mid-task.
- [ ] Automated, expert and user evidence are reported separately, and anything not done is marked NOT RUN.
- [ ] Findings state condition, failure, affected function, severity and repair, and the affected condition was rerun.
