# Interactive and real-time motion: production worksheet

Fill in the sections the job needs and leave the rest out. Each build command writes a file you keep beside this sheet; each check line records what actually ran, on which build and device.

## 1. The job

- **Who acts, on what, and what must they understand afterwards:**
- **Host and input** (browser, native, installation, game engine; pointer, touch, keyboard, controller, sensor, operator console):
- **Devices and refresh rates it must run on:**
- **What must still work with motion reduced, a capability missing or a device lost:**

## 2. States and events

- **States** (stable, transient, resources held such as busy, focus trap, pointer capture):
- **Events** (user, timer, network, sensor, operator) and **who owns each animated property**:
- **For each transient state, what happens to every event that can arrive in it** (ignore with a reason, queue, coalesce, reverse, retarget, supersede):
- **Contract file:** `state.json`, checked with `scripts/state_machine_lint.py` (`assets/interaction-state-contract.schema.json`)

## 3. Input mapping and release (for drag, scrub, pinch, scroll, flick)

- **Mapping:** coordinate space, gain, dead zone, clamp or overscroll model (rational limit or power), hysteresis thresholds:
- **Release:** stay, snap, spring, coast, commit or cancel; decay rate with its unit (per second or per millisecond); admissible rest points:
- **Non-drag route to the same outcome:**
- **Build:** `scripts/input_motion_map.py`, `scripts/realtime_motion_builder.py inertia`, `rubber-band`

## 4. Timing and dynamics

- **Duration, curve or spring (stiffness, damping, mass) per property, and why:**
- **Interruption policy per event, and what carries over (value, velocity):**
- **Integrator and frame-rate independence:**
- **Build:** `scripts/realtime_motion_builder.py` (`waapi`, `spring`, `retarget`, `progress-svg`), `scripts/interruption_sim.py`, `scripts/spring_integrator_audit.py`

## 5. Feedback and truth

- **Acknowledgement time, pending feedback, result cue, error and undo:**
- **Progress kind** (determinate with measured work, stages, indeterminate) and **what escalates when the wait is long:**
- **Check:** `scripts/progress_truth_audit.py`

## 6. Targets, focus and layout

- **Hit areas and spacing, reach, focus indicator and what can cover it, scroll behaviour, responsive changes:**
- **Check:** `scripts/target_acquisition_audit.py`, `scripts/scroll_trigger_sim.py`

## 7. Runtime budget and fallback

- **Frame budget at the slowest target refresh rate, measured costs, quality levels and the order things degrade in:**
- **Measured:** frame pacing, input-to-photon latency (say which stages the number covers):
- **Check:** `scripts/frame_scheduler_sim.py`, `scripts/interaction_dynamics_lab.py`, `scripts/latency_budget.py`

## 8. Live show control (if there is a show)

- **Clock authority and source, tolerance, drift and resync points:**
- **Cue list, retrigger/early/late policy per cue, recovery points, safe state:**
- **Devices with latency, jitter and loss timeout; operator controls and their visible feedback:**
- **Rehearsal cases run on the real hardware** (duplicate trigger, skipped cue, late cue, restart, clock jump, device loss, takeover and release):
- **Check:** `scripts/show_control_state_lint.py`, `scripts/show_cue_rehearsal.py` (`assets/live-show-control.schema.json`)

## 9. Reduced motion and access

- **Reduced version of each state: facts, actions, status, focus:**
- **Flash and moving-area screen of the captured frames:**
- **Check:** `scripts/reduced_motion_state_map.py`, `scripts/browser_frame_capture.py screen`

## 10. Evidence and delivery

| Check | Command or method | Build and device | Result (PASS, WARN, FAIL, NOT RUN) |
|---|---|---|---|
| | | | |

- **Judged by people** (first action, task success, repeat use) and what was learned (`scripts/experiment_analysis.py`):
- **Files delivered, and the exact build that passed the checks above:**
- **Not tested:**
