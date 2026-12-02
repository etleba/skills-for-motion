# Runtime Diagnosis and Capture

> **Load when:** an animation misbehaves in a real page or engine (it does not run, ends wrong, stutters, responds late, shimmers) and you need to find the cause; or when browser-rendered motion must be captured as frames at controlled times. For deciding budgets and what to degrade, load `runtime-performance-fallback-and-qa.md`.

Diagnose in this order: say what is observed, reproduce it, find the stage that causes it, change one thing, and observe again. Different symptoms have different stages.

| Symptom | Stage to look at | Section |
|---|---|---|
| Nothing animates, or it ends in the wrong state | Trigger, values, interpolation, lifetime, competing writers | 3 |
| Animates but stutters | Frame intervals, then the pipeline cost | 1 and 2 |
| Responds late to input | Input-to-feedback latency | 1 |
| Shimmers or ghosts in a sequence | Sampling, history, noise | 6 |
| Geometry flickers or is cut off | Clipping and depth | 7 |
| Captured frames do not match the live page | Capture conditions | 4 |

## 1. Look at the frames, not the average

Average frames per second hides the stall that people see. Record the timestamp of each presented frame (in a browser, from a `requestAnimationFrame` loop), and look at the intervals: long gaps, repeated frames, uneven pacing. Then reproduce the task that triggers it and improve the work that causes it.

`python scripts/interaction_dynamics_lab.py --mode frame-pacing --input trace.json` reads `timestamps_ms` and, with `refresh_hz`, reports the intervals, dropped refreshes, the frame-count pattern (alternating two and three refreshes is judder, for example from a 30 fps animation on a 60 Hz display), the 1 percent low, the longest stall, and warnings or failures for stalls (a gap over 250 ms fails). Run it on a trace from the real task, not on an idle page; a loop with one 70 ms stall in every 25 frames shows 54 fps on average, 15 dropped refreshes and a 67 ms gap, though most frames are fine.

Measure input-to-feedback latency separately. `python scripts/latency_budget.py spec.json` analyses measured stage traces (input, dispatch, compute end, render end, present) as percentiles per stage and end to end, and says which stage dominates at p95. A trace that stops before presentation is flagged: add the wait for the next refresh and the display's own delay before calling it photon latency. With a recorded input trace and the displayed response (`response`), it reports the onset delay and the tracking lag that best aligns the two, so a dragged object that trails the pointer has a number, and a budget can be tested. Name what each number covers, and never call timer or dispatch time input-to-photon latency. A claim of "60 fps" is not evidence that nothing is seen to stall.

## 2. Trace a property through the rendering pipeline

A change flows through style, layout, paint, compositing and presentation, and each property enters at a different point.

| Property | Where it enters | Typical cost |
|---|---|---|
| `transform`, `opacity` on a promoted layer | Compositing | Cheap; the main thread is not involved |
| `filter`, `backdrop-filter`, `mask`, `clip-path`, `box-shadow` | Paint and raster, often GPU memory | Costs scale with area and radius |
| `width`, `height`, `top`, `left`, `margin`, font size | Layout, then paint | Triggers reflow of what depends on it |
| Script-driven style changes each frame | Style, layout, paint on the main thread | Competes with everything else |
| Many layers or a very large layer | Memory and compositing | Allocation, texture upload, garbage collection |

Find which stages the animated property triggers on the target, with the browser's performance recording on a representative device. Choose an equivalent implementation (animate a transform instead of position, fade instead of resize) or reduce the work (a smaller area, a lower blur radius, fewer layers) where the observed cost harms the motion. Transforms and opacity are good first choices; a true resize, a mask, a render or a simulation may need other work. Do not assume acceleration from a property name, and test on a mid-range device and a busy scene.

## 3. Diagnose a browser transition

Work down this list in order; stop at the first cause.

1. **Trigger.** Did the class or style change actually happen, once, at the time expected? Log it. A transition does nothing if the value never changes, or changes on a frame in which the element did not exist yet.
2. **Resolved values.** Read the computed values at the start and the end. Properties set to `auto`, to `display: none` or from a missing starting value cannot be interpolated; a property that is not animatable changes at once.
3. **Interpolation.** Are the from and to values compatible in type and unit? Is a transform replaced or composed with another (the order of functions changes the result)? Is the property discrete?
4. **Lifetime.** Was an animation created? List them with `document.getAnimations()` and read each one's target, name or property, play state and current time. Did it finish and revert (no fill), or get cancelled because the element was removed or a new one replaced it?
5. **Competing writers.** Another animation, an inline style, a more specific or `!important` rule, a custom property, or script that writes the style every frame will override or fight it.

Correct the responsible trigger, cascade, transform composition, visibility or fill behaviour. Separate a missing or overridden animation from one with a poorly shaped curve: if it runs but feels wrong, go to the interruption and transitions references. A persistent end state, an exit animation, a layout transition and a repeated trigger each have different lifetime needs. The browser's animation inspector shows the same lifetimes visually and can slow playback (Chrome offers 25% and 10%), which helps with steps 3 and 4; use logging and `getAnimations()` where no inspector is available (a webview, a device).

## 4. Capture browser motion at controlled times

Live screenshots taken by wall clock cannot reproduce a state. Capture at logical times instead.

`python scripts/browser_frame_capture.py capture --url page.html --out-dir frames --times 0,100,200,300 --viewport 800x600 --dpr 1 --seed 1` loads the page in headless Chrome or Edge, fixes the viewport and pixel ratio, seeds `Math.random` before any page script runs, waits for the page and its fonts, seeks CSS animations, transitions, Web Animations and SVG SMIL to each time, waits for two animation frames so the frame has finished, and saves a PNG for each time with a manifest (browser, viewport, seed, time, file hash and what was seeked). Use `--fps 30 --duration-ms 1000` for evenly spaced frames, `--reduced-motion` or `--dark` to emulate preferences, `--settle-ms` for late-loading assets, and `--force` to replace earlier frames. If the tool finds nothing to seek it says so: motion driven by script must expose a time interface (for example `window.seek(ms)`) and be named with `--seek-fn window.seek`.

Limits to keep in mind: a simulation whose state at time `t` depends on earlier steps cannot be seeked, and has to be advanced step by step from the start; equal logical times do not give identical pixels across machines, because fonts, GPU and text rendering differ; a capture is of one viewport and ratio. Use `screen` on the frames for flashing and moving area, and `compare` to measure how two frame sets differ (for a before-and-after change).

## 5. Verify the fix

Reproduce the original task, collect the same trace or frames, and compare. Keep the earlier output beside the new one. If a measurement was not repeated after the change, it is NOT RUN.

## 6. Instability across a rendered sequence

When a rendered or real-time sequence shimmers, flickers or ghosts, separate the causes before turning up quality: spatial sampling noise inside each frame, too few samples in time (motion), an adaptive budget that changes between frames, and denoiser or random-seed behaviour that does not stay consistent. Probe spatial and temporal settings independently, inspect the places where history fails (newly uncovered areas and fast edges), and spend more samples where the failure occurs rather than everywhere.

## 7. Clipping and depth

Set the near and far planes and the scene scale from the range that is actually visible. When geometry flickers where surfaces are close (depth fighting) or is cut off, inspect which geometry crosses the planes and how much depth precision is left at that distance, instead of widening the range, which spends precision everywhere. Reverse or logarithmic depth buffers are options where a large range is genuinely needed.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Smooth on average, one visible stall | One long frame | Read the intervals; find that frame's work |
| Judder at 30 fps on a 60 Hz display | Cadence mismatch | Match the refresh rate or a divisor |
| Transition does nothing | Value unchanged or not animatable | Check trigger and computed values |
| Animation ends at the wrong state | Fill or competing writer | List animations; check the cascade |
| Drag lags the finger | Smoothing or queued frames | Measure tracking lag; remove the stage |
| Captured frame is the final state at every time | Nothing seeked | Pass a seek function |
| Frames differ between machines | Fonts or GPU | Pin fonts; compare per machine |

## Completion checks

- [ ] The symptom was reproduced and classified before anything was changed.
- [ ] Frame intervals and latency were measured on the real task, with the scope of each number stated.
- [ ] The animated property's pipeline cost was found on a representative device.
- [ ] Transitions were checked in order: trigger, values, interpolation, lifetime, competing writers.
- [ ] Captures used fixed viewport, ratio, seed and logical times, and the seek was confirmed.
- [ ] The fix was verified with the same measurement.
