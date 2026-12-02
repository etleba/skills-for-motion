# Specialist Orchestration and Handoff

Use this reference when a selected direction must become actionable work across animation/performance, typography, 3D, simulation, camera, compositing, colour/light, sound, interaction, or other production disciplines.

## Assign ownership by decision

Give each discipline the decisions it can actually make. Define the shared invariants it must preserve, then keep one authoritative owner for each state, timing value, camera, geometry, colour interpretation, or other shared parameter.

Specify interfaces in concrete production terms where they matter: coordinate system, units, timebase, frame range, geometry, camera, colour/alpha, caches, event/cue IDs, text/data semantics, and source versions.

Do not turn this into a generic team chart. Ownership exists here to prevent contradictory production edits.

## Order only real dependencies

Lock upstream decisions only as far as downstream work requires. Use proxy assets or caches to unblock parallel work while marking the assumption they embody.

When an upstream change invalidates a downstream render, cache, rig, comp, or timing contract, reissue that dependency before judging the stale output. Do not polish a downstream artefact whose premise has changed.

Use `scripts/handoff_matrix.py` when a task/dependency/deliverable graph is large enough that missing files, hashes, owners, or cycles are error-prone to inspect manually.

## Review integration before departmental finish

Specialists should critique their own craft, but art direction resolves cross-domain collisions against the motion thesis. Review the integrated piece at representative fidelity before finalising isolated departments.

Useful collisions include readability versus camera, performance versus effect density, material versus render budget, sound versus reading time, or generated imagery versus established identity. Isolate the contributing system when diagnosis is unclear, then restore the combined result after repair.

When a real trade-off remains between feasible implementations, use `scripts/direction_matrix.py analyse` only after hard requirements have been applied and the criteria have stable meanings.

## Handoff the direction, not the history

Provide what another practitioner needs to reproduce the selected result:
- motion thesis and shared invariants;
- selected rules, ranges, exclusions, and meaningful exceptions;
- locked production assets and exact candidate/version;
- authoritative state/timing owners and interface conventions;
- representative proof and target context;
- unresolved risks and checks actually not run.

Do not include rejected alternatives, the discussion that led to the choice, or the research trail unless the user explicitly asks for that project record. The handoff is complete when the next specialist can make their part without inventing the governing relationships.
