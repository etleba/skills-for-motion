# Performance Lod Instancing and Memory

> **Load when:** LOD, instancing, working sets, projected geometric detail, memory budgeting or scene-scale performance decisions.
## Budget from the target workload

- Track geometry/instance counts, vertex/attribute buffers, textures, acceleration structures, render targets, shader complexity and CPU/GPU update costs relevant to the renderer.
- Do not report only one estimated buffer as total GPU memory.
- Profile representative worst/typical views.

## Use LOD by screen-space importance

- Choose geometry/material/effect LOD from projected size, distance, salience and motion, with hysteresis to avoid popping.
- Preserve silhouette and identity before fine detail.
- Crossfade/dither/morph LOD only when transition cost/artefact warrants it.

## Exploit instancing/culling

- Use instancing for shared assets, batching/indirect draw where supported, frustum/occlusion/distance culling.
- Maintain per-instance state efficiently.
- Do not instance away needed unique deformation/material.

## Manage streaming/lifetime

- Load/unload payloads/textures/caches according to scene need.
- Release GPU/runtime resources on teardown/context loss.
- Measure actual runtime rather than assuming authored budgets equal performance.

## Screen-space budgeting

A geometric LOD decision should be based on projected error, not distance alone. Estimate projected size/error under the actual camera and switch only when the difference is below the chosen visual threshold; add hysteresis between enter/exit thresholds to avoid toggling. `scripts/lod_projection_budget.py lod.json` (`object_width_m`, `depth_m`, `focal_length_mm`, `sensor_width_mm`, `image_width_px`, `lod_thresholds` with `name`, `min_px` and `exit_px`, and optionally the `current_lod`) projects the width in pixels and selects the level with that hysteresis.

For instance-heavy scenes, separate shared geometry/material memory from per-instance transform/attribute memory, plus textures, render targets, acceleration structures and driver/runtime overhead. Use measured GPU/CPU timings and memory counters where available rather than presenting an arithmetic buffer sum as total resource use.

## Failure modes to catch

- One component memory estimate called total memory.
- LOD switch pops repeatedly near threshold.
- Unique objects forced into instancing and lose required variation.
- Heavy offscreen population still updates every frame.

## Completion checks

- [ ] Budget covers material resource categories.
- [ ] LOD preserves silhouette/identity and has hysteresis.
- [ ] Representative runtime profiling/culling behaviour tested.

## Preserve authoritative state when runtime fidelity changes

For real-time 3D, reduce geometry, material, simulation and animation work independently according to what the current view and interaction actually need. A cheaper visible representation must continue from the same authoritative transform, phase, object identity and interaction state when it becomes important again.

Use hysteresis or another stable transition around LOD thresholds and test rapid camera oscillation, occlusion/reappearance and interruption. Do not let an LOD swap reset animation, reassign instance identity, lose a planted contact or restart a stateful simulation.

When the 3D scene is driven by live show control or external timecode, keep playback/cue state outside disposable render resources. Define the clock and tolerance the scene consumes, and make reconnect, retrigger and safe reset restore the correct scene state before expensive geometry or effects resume. The interaction/show-control system owns cue policy; this workflow owns whether 3D resource transitions preserve that state.
