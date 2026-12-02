# Direct Manipulation

> **Load when:** mapping a gesture, pointer, controller or live signal to motion that must track the input: dragging, scrubbing, pinching, rotating, pulling, flicking, scrolling with resistance, or driving a response from sound or a sensor; and when the same operation must be available without dragging.

Direct manipulation is a closed loop: input becomes a mapped value, the value becomes a visible change, and the person adjusts. Keep the loop tight, bounded and honest.

## 1. Keep the control-effect relation tight

While the input is held, the object follows it. Do not ease the object toward the pointer; the easing is lag, and the object starts to feel like an animation that is chasing the hand. Define the mapping explicitly:

- the coordinate space (and its conversion if layout, scroll or transforms sit between the pointer and the object);
- the gain (linear where physical correspondence matters; non-linear where precision near one region and reach elsewhere are both needed);
- the dead zone (so a resting hand or a noisy stick does not move things), whose edge must not make the output jump;
- the clamp or overtravel behaviour at the ends;
- hysteresis where entering and leaving a state need different thresholds (see section 5).

Check the mapping on real values, not by reading the formula. `python scripts/input_motion_map.py spec.json` samples a transfer function (dead zone, clamp, linear, smoothstep, smootherstep or power curve, optional overscroll) and reports gain, monotonicity, jumps between neighbouring samples and the gain step where overscroll begins. It does not judge feel: review that with real input on the real device, and measure the lag with `scripts/latency_budget.py` (see the runtime reference) rather than assuming it.

## 2. Resist at the edges: rubber band

When a drag goes past a limit, show resistance, and choose between two families on purpose.

**Rational (bounded).** For excess drag `x`, a limit `d` and a constant `c`, the displayed offset is `d * (1 - 1 / (x * c / d + 1))`. It approaches `d` and never passes it, so the visible stretch has a ceiling. Its slope at the boundary is `c` (about 0.55 gives the familiar stiff feel); the gain therefore steps from 1 to `c` where tracking ends. Set `c = 1` for a join with no step, at the cost of a softer feel at first.

**Power (unbounded, sublinear).** Use it when the response should keep resisting more and more without a ceiling. A pure power law has infinite slope at zero and depends on units, so define a knee: below it the object tracks 1:1, above it the offset is `e0 + (s / p) * ((1 + (x - e0) / s) ** p - 1)` with `0 < p < 1`, where `e0` is the knee, `s` the reference scale and `p` the exponent. The slope is 1 at the knee and falls as `(1 + (x - e0) / s) ** (p - 1)`.

Keep the sign and the boundary origin separate from the magnitude, in the same units as the drag. Do not substitute one family for the other silently: the power law is unbounded and its small-displacement slope differs.

Build either with `python scripts/realtime_motion_builder.py rubber-band --model rational --limit 120 --c 0.55 --output map.json` (or `--model power --knee 20 --scale 40 --exponent 0.5`); the file lists drag, offset and gain per sample. When the gesture ends, return or hand off from the displayed offset and the displayed velocity (the derivative of the mapped offset), never from the raw finger position.

## 3. Release: project, choose a rest, hand off

On release, decide whether the object stays, snaps, springs, coasts, commits or cancels, from semantic state and incoming velocity. Momentum suits a tossed card or a scroller; a settings slider usually needs precision, not coasting.

**Project the rest position.** For exponential decay `v(t) = v0 * exp(-f * t)` the object comes to rest at `x0 + v0 / f`, `f` being a decay rate per second. State the unit of the rate: a per-millisecond multiplier `r` (for example 0.998) is `f = -1000 * ln(r)` per second. Two other conventions give nearby but different answers for `r = 0.998` and `v0 = 1000` units per second: continuous decay, 499.5; per-millisecond steps with decay applied before the step, `v0 / 1000 * r / (1 - r)`, 499.0; with the step taken before the decay, `v0 / 1000 / (1 - r)`, 500.0. Pick one and use it for both the projection and the animation, or the object will stop somewhere other than where you predicted.

**Choose an admissible rest.** Project, then choose among allowed rests (pages, snap points, bounds) by distance from the projection, and keep the choice inside the bounds and tolerance. For paging, a short flick should still turn the page: decide the speed above which the projection wins over the nearest page. Do not project beyond content.

**Hand off to a settling controller.** When the object has slowed to a stated speed, start a spring from its current position and velocity toward the chosen rest, so the landing has no kink. Build it with `python scripts/realtime_motion_builder.py inertia --start 0 --velocity 1800 --rate-per-ms 0.998 --model geometric --snap 0,320,640 --handoff-speed 200 --stiffness 180 --damping 26 --max-duration 6 --output release.json`. The file holds the track, the projected rest, the chosen snap target and the spring track from the handoff. The decay track steps by the exact integral of each frame, so its end does not depend on the frame rate; give it a `--max-duration` long enough for the speed to fall to `--stop`, or the track ends before the object does.

## 4. Smooth noisy input only where it does not add lag

Smoothing between the finger and a dragged object is lag. Smooth a signal that is noisy and not directly displayed (a sensor, a stylus, a velocity estimate). `python scripts/interaction_dynamics_lab.py --mode one-euro --input trace.json` applies a speed-adaptive filter: tune the minimum cutoff on a held pointer until jitter at rest is gone, then raise `beta` until the lag during fast moves is acceptable; the report gives jitter before and after and the lag at best alignment. A fixed exponential filter (`--mode ema`) trades jitter and lag with one number and its meaning changes with the frame rate: set it from a time constant, `alpha = 1 - exp(-dt / tau)`.

## 5. Use live signals (audio, sensors) as input

A signal that drives motion needs the same care as a pointer.

- **Level.** The windowed RMS of audio, `sqrt(mean(x**2))` over a window, tracks energy. Record the sample rate, how channels were combined, the window and hop lengths, and the timeline origin, and stamp each value at its window centre. A longer window smooths more and places events later, by about half a window. RMS is neither perceived loudness nor importance.
- **Onsets.** Take the positive difference of the envelope (the signed difference also records decays), threshold it, keep only local peaks, and enforce a minimum spacing suited to the source so a noisy or sustained sound does not retrigger one accent. Decide whether each detected onset deserves an accent in its temporal and narrative context.
- **Response shape.** Give the control separate attack and release: `alpha = 1 - exp(-dt / tau)` for each, a short attack so a sharp sound triggers promptly, a longer release so the decay reads, and a gate with two thresholds so noise near one level does not make the picture chatter. Choose the time constants from the bandwidth of the animated property and the real update interval; a frame is the shortest response you can show. Compare tracking delay against over-smoothing against the intended cue.

Run `python scripts/interaction_dynamics_lab.py --mode envelope --input audio.json` for RMS, onset strength and picked onsets, and `--mode attack-release` for the shaped control and its gate toggles.

## 6. Give the same outcome without dragging

Every drag needs a route to the same result that does not require holding and moving precisely: step buttons or arrow keys for a scrubber, move up and move down for reordering, numeric or typed entry for a value or a range, tap to place for positioning. The alternative performs the operation, it does not merely describe it. Check the feedback, the intermediate state and the reversal of the alternative the same way as for the drag. Keyboard and assistive access reach the same semantic outcomes.

## 7. Stress the interaction

Test negative and oversized input, a fast reversal, pointer cancellation, loss of capture (the pointer leaves the window), resize during a drag, a different pixel ratio, and reduced motion. Make the release depend on the last stable velocity, not on one noisy final sample. Measure mapping continuity and clamp behaviour with the script, and review feel with real input.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Object trails the finger | Easing between pointer and object | Track directly; move smoothing elsewhere |
| Object jumps when the drag leaves the dead zone | Dead zone not rescaled | Check the gain step with the mapping tool |
| Object stops short of or past where the flick predicted | Mixed decay conventions or units | Use one convention and unit for both |
| Overscroll feels abrupt at the boundary | Gain step from 1 to `c` | Set `c = 1` or use the power form with a knee |
| Release kinks | New motion starts at zero velocity | Hand off from displayed position and velocity |
| State flickers near a threshold | One threshold for entry and exit | Two thresholds |
| Accent fires repeatedly on a noisy sound | No minimum spacing | Peak-pick with spacing |
| Drag works, keyboard cannot | No equivalent control | Add stepping controls |

## Completion checks

- [ ] The coordinate space, gain, dead zone, clamp or overscroll model, and hysteresis are stated and sampled.
- [ ] Release uses actual position and velocity, one decay convention and unit, an admissible rest, and a spring handoff.
- [ ] Noisy input is filtered only where the filter adds no visible lag.
- [ ] Live-signal responses have separate attack and release and a gate.
- [ ] A non-drag route reaches the same outcome with the same feedback and reversal.
- [ ] Cancellation, lost capture, resize and reduced motion were exercised.
