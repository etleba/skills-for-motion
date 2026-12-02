# Timing, Easing and Spacing

> **Load when:** duration, latency, spacing, easing, springs, keyed tracks, presentation cadence or temporal sampling determine how a motion event reads.

## Separate the clocks and representations

Do not collapse every temporal problem into an easing curve. Record separately:

- input or cause time and first visible response latency;
- animation duration and any preparation, hold or settle intervals;
- geometric path and distance travelled;
- spacing/progress through that path;
- presentation or exposure intervals at the delivered timebase;
- shutter interval or other temporal integration used by the renderer.

A fast curve cannot repair delayed feedback, and a 500 ms clip may contain far less than 500 ms of stable information. Review the actual event at real speed.

## Choose or calculate duration from the event

Duration depends on travel, affected scale/area, task, repetition and viewing conditions. Vendor duration bands are useful starting specimens only when their context matches.

When a project needs a scalable duration relationship, calibrate it from an authored reference event rather than inventing one universal millisecond value. `../scripts/dynamic_duration.py` derives candidate durations from a reference distance/duration plus explicit distance, area, viewing and task multipliers. Its exponents and bounds are caller-authored; it is not presented as IBM, Material or another vendor's proprietary formula. Fit each exponent from two authored events that differ in that quantity only: the distance factor is the distance ratio raised to `distance_exponent` (required), so the exponent is the log of the duration ratio over the log of the distance ratio, where 0 holds duration fixed and 1 holds average speed fixed (the tool refuses a negative exponent, so use 0 in place of a negative fit). `area_exponent` and `viewing_scale_exponent` work the same way on `area_ratio` and `viewing_scale_ratio`. Set `min_ms` at the shortest duration at which the changed state is still recognised at real speed and `max_ms` at the longest before it reads as delay, and read `clamped` in the output to see when a bound, not the relationship, set the result. To recover a named system's behaviour, use its documented durations at two sizes as those reference events, because the tool holds no vendor formula.

Compare entry, exit and in-place changes separately. Asymmetry is a design choice, not a mandatory ratio. Keep latency before motion, motion duration and total phrase time distinct.
## Evaluate easing in the representation actually used

For CSS-style cubic Bézier timing, solve the x/time curve before reading the y/progress curve. `../scripts/bezier_profile.py` performs that time-domain inversion and reports sampled progress, velocity and acceleration. X controls must remain valid for the target representation; y controls may overshoot when the driven property permits it. Read onset and arrival from `velocity` in the first and last samples: the start slope is `y1` over `x1` and the end slope is (1 minus `y2`) over (1 minus `x2`), so a large value at either end is an abrupt start or a blunt landing unless that is the intent, and overshoot shows as an `output_range` outside 0 to 1 with an `output-reversal` warning when it rings back. To correct one, search rather than hand-pick new controls: give `../scripts/motion_candidate_search.py` (family `bezier`) a grid that includes lower `y1` or higher `x1` values for a softer start and `y2` nearer 1 or lower `x2` for a softer landing, with `max_overshoot` set to 0 and `y1` and `y2` kept between 0 and 1 when the driven property must not pass its target; profile the chosen candidate here, read the same samples again and judge the curve on the driven property at speed.

Use linear motion deliberately when constant progress is the right relationship. Curve names are conventions, not meanings.

For staged motion, use a piecewise keyed track rather than forcing one global ease across preparation, travel, hold, reversal and settle. `../scripts/piecewise_track.py` evaluates scalar timed keys with an easing per interval, rejects ambiguous duplicate times and makes boundary velocity changes inspectable. Missing times may be evenly distributed only when that policy is explicitly requested.

At a key boundary, distinguish value continuity from derivative continuity. A continuous position with a velocity jump reads as an impulse or control discontinuity unless that is the intended event. To remove an unintended jump, read `velocity_jump_per_ms` for each key in the script's `boundaries` output and change the easing of one or both intervals that meet there until the incoming and outgoing velocities match: for a stop, ease out of one and into the next so both are zero, and for movement that carries through the key, give both intervals a matching slope there with a `cubic-bezier(...)` easing. If no pairing works, move the key's time or value, or merge the two intervals into one when the key marks no real stage. Rerun and read the boundary row again.

## Use springs as stateful response

A spring is defined by a model and initial state, not a vague bounce label. Record mass, stiffness, damping coefficient, initial position, target and initial velocity, or a correctly converted equivalent parameterisation.

`../scripts/spring_response.py` samples an analytic second-order response across underdamped, critical and overdamped regimes and reports `regime`, `damping_ratio`, `overshoot` and `settling_time`. Choose the regime from what the property may do at its target: underdamped (damping ratio below 1) when overshoot and ring-back suit the property and the event, critical (ratio 1) for the quickest return with no overshoot, overdamped (above 1) when the property must never pass its target, such as an opacity, a panel meeting a hard edge or a value with a limit, and a slower tail is acceptable. Choose positional and velocity settling tolerances for the actual property and observation window. `settle_tolerance` defaults to 0.02. Unless `settle_velocity_tolerance` is set, the velocity tolerance is derived as the position tolerance times the larger of 1 and the travel distance, times the frame rate over 10, which is one position tolerance of travel per ten frames when the travel is 1 or less; set both for the property rather than accept the derived value, and read `settling_time` as the first sample after which every later sample stays inside both. A spring that has not settled inside the supplied window is unresolved, not a zero-duration success. If it has not settled, change the damping toward critical (raise it for an underdamped spring, lower it for an overdamped one), or, to settle sooner without changing the regime, raise stiffness and damping together with damping in proportion to the square root of stiffness at a fixed mass, and lengthen the window only if the property really allows more time.

When input retargets a moving object, preserve the state the next controller actually consumes. Do not restart a canned ease and silently erase incoming velocity.

When several candidate curves or springs must be compared against explicit mechanical objectives rather than by eye (a duration/overshoot budget, a peak-jerk ceiling, a settling-time target), use `../scripts/motion_candidate_search.py` to score the authored candidate grid and inspect the Pareto set. Its score is a caller-authored proxy over the tested grid; it selects among the candidates actually supplied, it does not discover a global optimum outside them or replace judging the winning candidate at real speed.
## Inspect presentation cadence and exposure

Frame rate averages can hide a visible stall. Inspect individual presentation intervals, repeated states and input-to-feedback latency when the experience depends on smooth response. `../scripts/exposure_schedule.py` can analyse authored or observed presentation intervals and discrete exposure schedules; it does not diagnose the renderer that caused a stall. In its `pacing` mode an interval is a long gap when it exceeds `long_gap_factor` times the median interval, and the factor defaults to 1.5. Choose it from the smallest stall that matters: at a steady cadence one dropped frame doubles the interval, so a factor of 2 or more can miss it. Take the timestamps from the real task that triggers the stall, not from an idle page: pass them as `presentation_times_ms`, add `state_keys` to list repeated states under `repeated_state_boundaries`, and add `input_time_ms` with `feedback_time_ms` to get `input_to_feedback_ms`. The script cannot name the cause of a long interval, so profile the task there, reduce the work done during that interval and run the same task again.

For drawn, stepped or deliberately held motion, state how long each rendered state is presented. Image count is not duration. Preserve meaningful boundaries when merging unchanged exposures or converting to another timebase.

Smears and motion blur alter visible spacing and recognition. Treat them as temporal image integrations, not merely decoration. When true shutter blur matters, sample changing state across an explicit shutter interval in the producing renderer; a post-process blur of one sharp frame is a different operation. Where the geometry changes topology inside the interval (pieces split, merge or appear), evaluate the scene at each subframe time instead of interpolating vertex positions between the two ends of the frame, because vertices with no counterpart on the other side cannot interpolate; the animating-in-3d Skill owns that render set-up.

When delivery requires coarser timing units, distribute quantisation error across the sequence and compare requested versus delivered totals and important boundaries. Do not hide all accumulated error in one final frame. Give `../scripts/exposure_schedule.py quantize` the target's own `quantum_ms`, `min_ms` and `max_ms`; a bound can make the requested total impossible to keep, so read `total_error_ms` and each item's `error_ms`, and if an important boundary lands off, change the neighbouring durations that are free to move, rerun and decode the delivered file to compare against the requested times.

## Diagnose timing failures

| Symptom | Inspect | Repair |
| --- | --- | --- |
| same duration feels wrong at another scale | travel, affected area and viewing context | recalibrate duration relationship |
| curve graph looks right, motion does not | distance/property and time-domain evaluation | inspect actual driven property at speed |
| retarget produces a tiny hitch | incoming position/velocity and boundary derivative | preserve state or choose an explicit discontinuity |
| high average FPS still feels jerky | individual presentation intervals | find long/repeated frames and upstream work |
| stepped animation drifts after export | exposure durations and target timebase | quantise the schedule as a sequence, then decode-check |
| blur erases the important state | shutter/exposure interval and recognition window | shorten exposure, change motion or preserve a stable state |

## Completion

Timing is resolved when latency, duration, path, progress, holds, exposures and sampling are not confused; the chosen curve/spring/keyed model is evaluated correctly; scalable duration rules are calibrated rather than universal; presentation irregularities and delivery-time quantisation are separated from design timing; and final judgement is made on the actual motion at intended playback.