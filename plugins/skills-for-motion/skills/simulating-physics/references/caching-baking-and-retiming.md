# Caching Baking and Retiming

> **Load when:** baking simulations, versioning caches, checkpointing, distributing simulation/render jobs, or retiming cached dynamics

## Cache at stable deterministic boundaries

- Record input geometry/animation, solver/config, seed, frame/time range, substeps and dependencies.
- Cache expensive state only after upstream changes likely to invalidate it are controlled.
- Use hashes/version identifiers for safe resume/reuse.

## Validate cache completeness

- Check frame coverage, missing/corrupt files, topology/point-count expectations, bounds and selected state metrics.
- Do not infer visual correctness from filenames.
- Keep partial/incomplete caches clearly separate.

## Retiming responsibly

- Interpolation/nearest-frame retime can change velocity/contact/fluid material response.
- For moderate editorial retime, interpolate fields/geometry with awareness of topology/phase; for major physics changes, resim.
- Preserve event/cue alignment.

## Rebuild and handoff

- Invalidate descendants when upstream dependency changes.
- Package caches with scale/timebase/space/format conventions.
- Cache metadata should contain only the dependencies, versions, parameters, seeds, timebase and coordinate conventions needed to reproduce or invalidate the simulation.

## Failure modes to catch

- Cache reused after body/shader/source edit not in key.
- Nearest-frame retime creates stutter/contact errors.
- Partial cache mistaken complete.
- Absolute build paths in handoff.

## Completion checks

- [ ] Cache dependencies/version/seed/timebase recorded.
- [ ] Completeness/integrity checked.
- [ ] Retiming method matches physical/visual tolerance.

## Treat a cache as derived state with explicit invalidators

A useful cache contract binds the cached state to the inputs that determine it: source scene/geometry, solver and version, units/timebase, frame range, seed, material/force settings, collision representation and restart/checkpoint state where continuation is expected.

Validate more than metadata presence. For per-frame caches, open the declared paths, detect duplicate/missing frames and verify any declared hashes. For a container cache, verify the container path/hash and record the internal frame/state coverage the format exposes. Compare the dependency snapshot stored with the cache against the current upstream snapshot; a mismatch means the cache is stale even if every file exists.

Use `scripts/simulation_cache_manifest.py` for those bounded checks. It can verify actual file existence/hashes, per-frame or container layout and dependency snapshot equality, and it checks that a declared restart checkpoint names a frame inside the range and lists its state fields; it cannot show that the solver restores from that checkpoint (see the restart test below). It does not parse arbitrary DCC cache internals or prove that the cached motion is aesthetically or physically correct.

## Retime state with explicit interpolation ownership

Define source time `s(t_out)` for every output sample. For each requested source time, locate the bracketing cache samples and decide whether the state representation can legitimately interpolate between them.

- fixed-topology numeric state may support linear or representation-specific interpolation;
- rigid orientation needs an orientation-aware rule rather than component-wise averaging;
- particles need persistent IDs and birth/death handling;
- contacts/fracture/topology changes usually need event-aware sampling or resimulation;
- sparse grids/volumes need representation-specific resampling.

Use `scripts/cache_retime_map.py` to return bracketing samples/weights and optionally interpolate compatible numeric state. It also reports the local source-time/output-time scale so velocity semantics can be adjusted deliberately. Choose `fail`, `hold` or `extrapolate` for out-of-range source time explicitly rather than silently clamping. Set it as `outside_policy`. The default, `fail`, lists each output sample whose source time falls outside the cache in `outside_indices`, reports `status: FAIL` and exits non-zero. `hold` repeats the end sample and `extrapolate` continues the end segment; both report `WARN`, leave `outside_indices` empty and mark each affected mapping row with `outside_source_range`. Use `hold` only where the cached state is at rest at that end (before the first frame or after the settle), and `extrapolate` only for a short stretch of smooth numeric state (the script refuses it for orientations). Otherwise bake the missing source frames or shorten the retime map so no output time needs them, then rerun with `fail` and require an empty `outside_indices`.

Retiming samples is not resimulation. If changing timing must alter contact order, momentum exchange, material response or solver state, return to the simulation rather than forcing interpolation to invent the missing dynamics.

When the cache stores velocities as well as positions, a retime can use them instead of blending two frames along a straight chord. Cubic Hermite interpolation between two samples matches both positions and both velocities (scale the velocities by the sample spacing). A stored velocity field over space can instead be integrated, advecting points from the nearest sample to the requested source time. Either way, subframe samples follow the motion's curved path, which matters for slow motion, spinning debris and motion-blur samples. `scripts/cache_retime_map.py` blends linearly (and slerps orientations), so do this step in the cache tool when the chord error shows. This is still only a change of time parameterisation: the forces and the outcome are the ones that were simulated.

When a retime is meant to even out the speed, for example smoothing a ramp that feels lumpy, keep the deliberate accents fixed: an impact frame, a hit-stop, a snap or the settle. Smooth the mapping `s(t_out)` only between those anchors, then check that each anchor still lands on its intended output frame.

## Bake chained simulations in dependency order

Real shots chain simulations: rigid destruction drives debris, debris emits smoke, smoke drives a volume render, and a cloth sim reads the animated body. When an upstream input changes, every downstream cache that read it is stale from the first affected frame, even if its own settings did not change.

Plan the rebake before running anything:

1. declare each cache's upstream caches, frame range, the input snapshot it was baked from and the current inputs;
2. order caches so every upstream bakes before its consumers, and reject cycles, which mean two simulations read each other's output and need a coupled solve or an explicit iteration;
3. find the first invalid frame for each cache. It is the earliest of its own change and every stale upstream's first invalid frame;
4. restart each stale cache from its latest restart checkpoint at or before that frame. With no usable checkpoint, rebake the whole range;
5. bake in order, then validate each cache with `scripts/simulation_cache_manifest.py` before downstream work consumes it, and stop at the first cache that fails.

`scripts/bake_dependency_plan.py` performs this planning. It assumes one shared timebase; convert frame numbers first when caches use different rates. A checkpoint counts only if the solver actually restores its hidden state: velocities, constraint multipliers, sleeping flags, random-number state and any accumulated plastic or damage history. Prove a checkpoint by restarting from it: rebake a short span from that frame with the same inputs and compare the frames with the existing bake (equal hashes for a deterministic solver, otherwise within the difference you get by running the scene twice from the start). If they diverge, a state field is missing from the checkpoint: add it and test again, and until it passes drop that frame from `restart_frames` so the plan restarts from an earlier one or from the start. Place checkpoints just before the frames you expect to revise (impacts, contacts, hand-offs from animation) so a change there restarts close to it, and give `changed_from_frame` when an edit starts partway through the range; without it the plan treats the cache's first frame as changed and rebakes everything.

## Treat long bakes as resumable work

A long bake should survive interruption without corrupting what already exists. Write each frame or checkpoint to a temporary name and rename it into place only when it is complete. Key reuse decisions on input identity (scene, solver, version, parameters, seed), not on file presence. On resume, verify the last completed frame before continuing. Never overwrite source caches in place during a retime or conversion; write a new versioned cache.

## Spot broken frames by file size before decoding everything

Per-frame caches of a steady simulation usually have similar file sizes. A frame far smaller or larger than the sequence median often means a truncated write, an empty or blank frame, or a scene change. With `verify_files`, `scripts/simulation_cache_manifest.py` flags frames whose size is far from the median (`size_outlier_ratio`, default 4) and treats zero-byte files as errors. Decode and inspect each flagged frame: legitimate events such as a large emission burst, a topology change or a compression keyframe also change file size.

## Retime orientations and velocities correctly

Two retime details are easy to get wrong:

- **Orientation:** never interpolate quaternions component by component. `q` and `-q` are the same orientation, so align the hemisphere before slerping, or the object spins the long way round. Give `scripts/cache_retime_map.py` `value_kind: "quaternion"` (with `quaternion_order` `wxyz` or `xyzw`). It slerps along the shorter arc and reports sign flips present in the source samples. If the original motion deliberately turned more than 180 degrees between two samples, the shortest arc is wrong; bake more samples instead.
- **Velocity:** cached velocities belong to source time. When output time runs at a different rate, velocity used for motion blur, downstream advection or particle stretching must be multiplied by the local rate `ds/dt`. A half-speed retime needs half the velocity, or the blur looks like the original speed while the motion is slow. Supply `velocity_values` and `output_times` to have the map return the scaled velocity per output sample.

## Reverse or ping-pong caches only when the physics allows it

Playing a cache backwards or ping-ponging it is cheap, but only some motion survives reversal. A pendulum, a sway or an idle oscillation can reverse. Smoke, splashes, fracture, footfalls, emission and anything that dissipates energy or creates irreversible change reads as wrong in reverse: smoke sucks into the source and debris reassembles. If a loop is needed, construct it: blend the end into the start state over an overlap, or simulate a genuinely periodic system. At the turnaround, check for a repeated endpoint frame and a velocity discontinuity.
