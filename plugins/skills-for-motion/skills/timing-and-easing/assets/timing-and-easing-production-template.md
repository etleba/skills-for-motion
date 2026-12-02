# Timing and Easing production workbench

Use this when a piece needs several foundational motion decisions kept together. Fill only the sections the job actually uses.

## Motion thesis

- What changes:
- Why it changes:
- What the viewer should understand or feel:
- First, second and final attention event:
- Representative playback/viewing condition:
- Most likely failure:

## States and continuity

- Before state:
- After state:
- Intermediate state that carries meaning, if any:
- Continuity carrier: identity / position / geometry / direction / velocity / phase / label / other
- Reversible?:
- Atomic/irreversible commitment, if any:
- Reduced-motion/static carrier for essential meaning:

For a reusable state system, encode the same decisions in `motion-state-map.schema.json` and inspect topology with `state_machine_lint.py`.

## Timing model

- Cause/input time:
- First visible response latency:
- Preparation:
- Main action:
- Recognition/hold:
- Settle/recovery:
- Total phrase duration:
Choose the temporal representation that matches the event:

- calibrated duration: `dynamic_duration.py`;
- cubic timing curve: `bezier_profile.py`;
- multi-key scalar track: `piecewise_track.py`;
- stateful spring: `spring_response.py`;
- discrete rendered-state exposure: `exposure_schedule.py`.

## Path, force and deformation

- Pivot/contact/support:
- Force or gesture axis:
- Geometric path:
- Progress/spacing model:
- Final camera/screen-space path checked?:
- Physical scale/units when relevant:
- Deformation direction and anchor:
- Conservation rule: none / projected area / volume
- Attached follow-through or performed secondary action:

Use `motion_builder.py`, `trajectory_search.py`, `kinematics_lab.py` or `deformation_sequence.py` only for the mechanical operation they actually own.

## Choreography and attention

| Event | Start | End | Purpose | Group/origin | Attention role | Dependency |
| --- | ---: | ---: | --- | --- | --- | --- |
|  |  |  |  |  |  |  |

- Intended unfamiliar-viewer first read:
- Stable anchor/stillness:
- Dense-overlap interval to inspect:
- Smallest competing cue to reduce if the read fails:
## Interruption, reversal and repetition

- State preserved at interruption:
- Coordinate/unit conversion at handoff:
- Retarget/reversal policy:
- Release/inertia or boundary resistance model, if any:
- Loop / reset / settle / idle model:
- Seam quantities that must close:
- Re-entry/restart behaviour:

Use `interruption_simulator.py` or `interaction_motion_lab.py` for bounded state-continuity mechanics and `loop_seam_audit.py` for loop closure diagnostics.

## Physical/numerical source motion

If a simulation/controller supplies the movement:

- model units and characteristic scale:
- integrator/solver named:
- timestep/substeps/iterations/resolution checked:
- contact/fracture/reset boundary handled explicitly:
- convergence comparison performed:

`integrator_comparison.py` is a transparent oscillator probe only. It does not certify a production solver.

## Final review

- Playback at intended speed and scale:
- First-read result with unfamiliar viewer when hierarchy is material:
- Dense/extreme/interrupted state:
- Repeated-view/loop condition:
- Reduced/fallback condition when relevant:
- Final encoded/rendered result:
- Remaining `NOT RUN` checks:

Do not deliver a different candidate after these checks without rerunning the checks affected by the change.
