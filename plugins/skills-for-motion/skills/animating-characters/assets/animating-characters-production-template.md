# Character Performance Workbench

Use this for a shot, state, loop or sequence when a written workbench helps keep performance decisions connected. Fill only the sections the job needs.

## Performance problem

- Performer / object:
- Situation:
- Immediate objective:
- Resistance or constraint:
- What the performer knows:
- What the audience knows:
- Action:
- Consequence / change:
- Intended viewing scale and camera:
- Primary performance question / failure to expose:

## Beat map

| Beat | Frame/time | Performer objective | Observable action | Gaze target | Contact/prop state | Audience should understand |
|---|---:|---|---|---|---|---|
| 1 |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |

Mark the beats where intention changes, not every technically convenient keyframe.

## Key poses and silhouette

For each important key record:

- line of action;
- support and balance;
- head/gaze direction;
- hand and foot intention;
- important negative spaces;
- prop or environment relationship;
- camera-relative silhouette risk;
- required deformation or view-specific cheat.

## Mechanics and contact

- Physical scale / stylisation:
- Centre-of-mass path:
- Support phases:
- Root/pelvis travel:
- Planted contacts and allowed slip:
- Force / impact / free-flight events:
- Joint limits or structural restrictions:
- Contact or mechanics tool to run, if any:

For locomotion, also record gait phase, support exchange, pelvis/shoulder counter-motion, head stabilisation and secondary attachments.

## Timing and exposure

| Event | Start | End | Kind | Spacing / easing | Exposure / hold | Why it is timed this way |
|---|---:|---:|---|---|---|---|
|  |  |  | key / breakdown / contact / accent / hold |  |  |  |

- Frame rate / timebase:
- Fastest performance accent:
- Longest recognition/read hold:
- Any stepped/on-twos/on-threes exposure:
- Piecewise timing or retarget behaviour:
- Repetition / loop behaviour:

## Dialogue and facial performance

- Final audio version:
- Phrase intention:
- Stressed words / syllables:
- Important closures / visemes:
- Head / eye / brow / jaw / gesture relationship:
- Coarticulation notes:
- Sound-on diagnostic:
- Sound-off acting diagnostic:
- Localised or recut audio implications:

## Capture, retarget and cleanup

- Capture channels and frame rate:
- Source coordinate / scale conventions:
- Channels treated as authoritative:
- Protected accents / asymmetries / contact phases:
- Noise or artefacts that may be smoothed:
- Explicit overrides:
- Target rig/proportion differences:
- Contact targets to preserve:
- Gaze and weight-transfer checks after retarget:

Use `capture_cleanup.py` for selective channel cleanup and `performance_retarget.py` for declared kinematic contact solves. Review the resulting motion at speed after either operation.

## Rig and deformation

- Required performance tasks:
- Animator-facing controls and spaces:
- IK/FK transitions:
- Space switches:
- Extreme stress poses:
- Correctives / deformer order:
- Skin influence limit and pruning policy:
- Target receiver / interchange route:
- Bake requirements:

Use `skin_weight_repair.py` only after deciding the valid joints, influence limit and acceptable pruning threshold. Test deformation after numerical repair.

## Secondary and physical response

- Primary driver:
- Secondary system:
- Lead / lag relationship:
- Stiffness / damping / material character:
- Collision / attachment assumptions:
- Simulation scale and timestep if relevant:
- Where the animator may override physics:
- Repeated-view / settle behaviour:

## Interactive or generated performance

If interactive:
- stable performance states;
- triggering input/event;
- startup, active/contact and recovery windows;
- interruption/cancellation/re-entry behaviour;
- pose/property owner during transitions;
- visible consequence of player choice.

If generated/reconstructed:
- source/reference role;
- identity invariants;
- authored temporal anchors;
- allowed dynamic regions;
- contacts/gaze that must persist;
- drift or reconstruction failures to inspect;
- editable fallback or correction representation.

## Shot and downstream context

- Preceding/following action:
- Editorial handles / cut version:
- Camera or crop changes:
- Motion blur / exposure consequences:
- Composite edge, matte or effect risks:
- Material / groom behaviour:
- Accessibility or alternate communication:

## Useful local checks

Record only tools that answer a current mechanical question:

| Question | Tool | Result / observation |
|---|---|---|
| Pose exposure / hold structure | `pose_timing_sheet.py` |  |
| Arc / turning behaviour | `arc_path_audit.py` |  |
| Spacing / velocity / accents | `spacing_chart.py` |  |
| Primary-secondary lag | `secondary_overlap.py` |  |
| Centre of mass / support | `body_mechanics_lab.py` |  |
| Contact drift | `contact_phase_audit.py` |  |
| Dialogue cue timing | `dialogue_cue_lint.py` |  |
| Declared rig topology / switch declarations | `rig_hierarchy_lint.py` |  |
| Retarget contact solve | `performance_retarget.py` |  |
| Skin influence repair | `skin_weight_repair.py` |  |

## Turnover

Preserve only continuation-critical information: frame/timebase, beat and pose timing, contact windows, gaze targets, final audio cues, rig/control-space assumptions, capture/retarget map, deformation limits, interaction state ownership, simulation dependencies, generated-motion anchors, bake/export assumptions and unresolved performance risks.
