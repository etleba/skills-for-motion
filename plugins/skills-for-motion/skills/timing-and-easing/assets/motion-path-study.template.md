# Motion path and state-continuity workbench

Use this when path geometry, spacing, retargeting or deformation is the unresolved layer.

## Mechanism

- Subject/property:
- Start/end state:
- Pivot / hinge / contact / path origin:
- Force or gesture axis:
- Final camera/viewing projection:
- Duration:
- Path units:

## Path candidates

| Candidate | Geometry | Progress model | Screen-space issue | Decision |
| --- | --- | --- | --- | --- |
| A |  |  |  |  |
| B |  |  |  |  |

Use `motion_builder.py path` for Catmull-Rom construction, `trajectory_search.py` for a bounded cubic search, and `kinematics_lab.py` for diagnostics on explicit timed samples.

## Deformation

- Direction axis:
- Anchor/contact:
- Primary scale over time:
- Conservation: none / projected area / volume
- Localisation/region where deformation applies:
- Actual geometry result inspected?:

`deformation_sequence.py` outputs transform parameters only. Apply them in the producing tool and inspect the real shape, silhouette and contact.
## Interruption / controller handoff

- Interruption time/state:
- Position preserved:
- Velocity/direction/phase preserved:
- Coordinate/unit conversion:
- Receiving model:
- Release close to target tested?:
- Reversal/undo semantic difference:

Use `interruption_simulator.py` for scalar Hermite continuity and `interaction_motion_lab.py` for discrete inertia or boundary-resistance mappings.

## Physical/numerical check

- Physical scale and units:
- Timestep/solver relationship:
- Contact/event boundary:
- Coarse versus fine result:
- Numerical artefact mistaken for style?:

Use `integrator_comparison.py` only as an oscillator/integrator teaching and diagnostic probe.

## Loop / repeated path

- Period and phase:
- Components that must realign:
- Position closure:
- Velocity closure:
- Acceleration/other state closure:
- Rendered seam checked?:

## Playback conclusion

- What failed at real speed:
- Earliest responsible layer:
- Smallest correction:
- Result after correction:
