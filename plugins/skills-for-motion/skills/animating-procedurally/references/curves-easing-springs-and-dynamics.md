# Curves, Easing, Springs and Dynamics

> **Load when:** building or analysing a timing curve, a keyed track, a motion path, a spring, a release or overscroll mapping, a ballistic segment, follow-through, or any procedure that steps a motion state forward in time.

Contents: choosing the family; easing and keyed tracks; paths and frames; springs and retargeting; releases and overscroll; stepping state forward; orientation; failure signatures; completion checks.

## Choose the family

| The motion is | Use | Because |
|---|---|---|
| an authored move between known states | an easing curve or keyed track | exact, bounded and directable |
| a response that must survive interruption | a spring with position and velocity state | it retargets from wherever it is |
| periodic | an oscillator (see the loops reference) | it closes by construction |
| many interacting parts or forces | a stepped model, or a solver | interactions emerge from the update |
| a released object coasting to rest | an exponential decay projection | the rest point is known before it arrives |

Do not simulate what a curve says more robustly. Keep units and initial conditions explicit in every case.

## Easing and keyed tracks

A timing function maps time progress to output progress. For CSS-style cubic-bezier curves the input progress is the curve's x, so x must be inverted to the curve parameter before reading y; sampling y over the raw parameter is a different, wrong curve.

Run `scripts/curve_sampler.py spec.json` with `{"mode": "css", "x1", "y1", "x2", "y2", "samples"}`. Read `start_slope` and `end_slope` (onset and arrival speed relative to the average), `output_range` (overshoot outside 0 to 1 is flagged), `peak_velocity` and `peak_acceleration`. Where dx/dt is zero at an end the derivative is reported as a finite-difference limit. These numbers match timing-and-easing' sampler exactly, so a curve tuned there behaves the same here.

Choose duration from the move, not from a platform constant: longer travel and larger areas need more time, small in-place changes less, and exits can be faster than entries. Compare entry, exit and in-place versions at real speed.

When one ease cannot express the move (a staged acceleration, a hold, a reversal), use a keyed track: `{"mode": "track", "keys": [{"t", "value", "ease"}], "times" or "fps"}` where each key's `ease` shapes the interval it starts (`linear`, `hold` or a cubic-bezier list). Two keys at one time make a jump (flagged); outside the keys the end values hold. A WARN `arrives-moving-into-hold` means an interval reaches its key with speed and the next interval holds, so the motion stops dead; ease out to a zero slope or keep the hit deliberately.

## Paths and frames

Keep path shape and progress along it separate. A spline's parameter is not distance, so equal parameter steps give uneven speed.

Run `scripts/curve_sampler.py` with `{"mode": "path", "segments": [[P0, P1, P2, P3], ...], "samples", "timing": {"duration", "ease"}, "up"}`. It builds an arc-length table, resamples at equal distance (or by an easing of distance over time), and reports per sample the point, tangent, curvature and spatial speed. In 3-D it transports a rotation-minimising frame along the path (double reflection) from the `up` hint; on a closed path it reports the twist left at the wrap, which must be spread along the loop or the orientation pops. Tangents that vanish (coincident control points) are flagged and the frame is carried across.

Every join is graded: G0 (touching), G1 (same direction), C1 (same speed too), G2 (same curvature). A sharp corner at a join is flagged; keep it only when the design wants a corner, and otherwise match tangents, and curvature too for slow camera or reflective moves.

Related construction:

- **Pivots and arcs.** Build a path from the real pivots or articulated chain when one exists, and inspect the screen-space track from the final camera for kinks, pivot drift and unreadable foreshortening.
- **Free flight.** Model a jump or throw from initial position and velocity under the chosen gravity and drag, connect takeoff, apex, impact and recovery to the body's own motion, and measure stylised departures (hang at the apex, faster fall) against the physical baseline.
- **Squash and stretch.** Deform along the direction of travel or force about the contact anchor; to keep projected area set the cross scale to the reciprocal of the stretch, to keep volume use its square root on each cross axis; or let apparent mass change on purpose.
- **Follow-through.** Separate the driver from attached parts and give the parts a lagged spring chain or authored overlap; inspect starts, reversals, contacts and stops for detachment, penetration, ringing and accidental unison.

## Springs and retargeting

Run `scripts/spring_sampler.py spec.json`. Give either `mass`, `stiffness`, `damping` or the perceptual pair `frequency_hz` and `damping_ratio` (converted with k = m(2 pi f)^2 and c = 2 zeta sqrt(km)), with `initial`, `target`, `velocity`, `duration`, `fps` and `settle_tolerance`. The solution is closed-form in all three regimes, so frame rate does not change the curve, and with default inputs it matches timing-and-easing sample for sample.

- **Retarget, never restart.** `retargets: [{"t", "target"}]` keeps position and velocity at each change; the report gives the velocity kept and the jump a restart from rest would have caused.
- **Velocity units.** `velocity_units: normalised` reads the start velocity as a share of the distance per second, as some engines expect; convert at the boundary and say which convention the receiver uses.
- **Damping regime.** Underdamped for lively arrivals that may overshoot, critical for the fastest arrival without overshoot, overdamped for heavy, sluggish settles. Choose from the property: overshoot on opacity or a progress bar is usually wrong; on a position it can read as weight.
- **Step sensitivity.** `compare_fps: [24, 60]` runs a fixed-step semi-implicit integrator at those rates against the exact response. FAIL `step-unstable` (omega times step at or above 2) means an engine stepping at that rate will explode; WARN `step-sensitive` means its error exceeds the settle tolerance. Substep, or sample the closed form.

## Releases and overscroll

- **Inertial release.** With velocity v and a decay rate k per second, position approaches x + v/k. A per-frame decay factor r at f frames per second is the same as k = -f ln r; mixing the two conventions is the commonest cause of releases that stop too early at high frame rates. Project the rest point, choose an admissible snap from it, and hand the moving state to a settling spring (`procedural_motion_builder.py handoff`, described in the parametric models reference).
- **Bounded overscroll.** Map excess drag d beyond the edge to L d / (L + |d|) with its sign: gain 1 at the edge, never beyond L. Choose L from the visible room.
- **Unbounded resistance.** Map to s (|d|/s)^p with sign, 0 < p < 1: it keeps growing but resists more. Near zero its slope is very steep, so join it to normal tracking with a short linear segment, and check the release back from the displayed position, not the finger's.

## Stepping state forward

When a procedure integrates a derivative (velocity from force, position from velocity):

| Scheme | Behaviour | Use |
|---|---|---|
| explicit Euler | gains energy; oscillators spiral out | almost never for motion that must hold its shape |
| semi-implicit (symplectic) Euler | velocity first, then position with the new velocity; energy stays bounded, stable while omega times step stays below 2 | the default for game-style updates |
| velocity Verlet | position from old velocity and acceleration, acceleration re-evaluated at the new position | smooth conservative systems |
| fourth-order Runge-Kutta | four evaluations, weights 1:2:2:1; very accurate on smooth problems; does not cure stiffness | accurate offline trajectories |
| implicit (backward) Euler | stable at any step; damps amplitude by 1/sqrt(1 + (omega h)^2) per step and lengthens the period | stiff parts where stability matters more than liveliness |

Compare runs at smaller steps, substeps and iteration counts and keep the step at which the phase, energy and contact timing stop changing. Handle contacts, cuts and resets at the event, not by hoping a step lands on them. Fast procedural instances can pass through thin obstacles between samples: test the swept segment between samples, or solve the time of impact and respond within the remaining step.

For deformation defined as a rate of change, integrate to the sample times requested; slowing time is a reparameterisation of the same motion, not a new simulation under new forces, and smoothing velocity must keep deliberate accents.

## Orientation

A unit quaternion and its negative are the same orientation. Align each sample to the hemisphere of the previous one before interpolating, measure rotation steps separately from sign flips, use real sample times for angular speed, and keep an authored turn of more than half a revolution as explicit intent rather than letting shortest-path interpolation undo it.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Uneven speed along a path | spline parameter used as distance | `curve_sampler.py` path mode, equal distance |
| Orientation pops at the loop point | frame twist not spread on a closed path | spread `closed_twist_deg` along the loop |
| Retargeted motion lurches | spring restarted from rest | `retargets`, or `handoff` to a spring |
| Release stops early at 120 Hz | per-frame decay used as per-second | convert with k = -f ln r |
| Spring explodes in the engine | step too long for the stiffness | `compare_fps`; substep |
| Motion halts dead into a hold | eased interval arrives with speed | end the interval on a zero slope |
| A fast element tunnels through a thin one | sampled, not swept, contact | sweep between samples or solve time of impact |

## Completion checks

- [ ] Every easing and track came from `curve_sampler.py`; overshoot and dead stops are intended.
- [ ] Paths are sampled by distance, joins are graded, and closed 3-D paths have their twist distributed.
- [ ] Springs came from `spring_sampler.py` with retargets keeping state, and step sensitivity was checked for the engine's rate.
- [ ] Release and overscroll mappings state their units and conventions.
