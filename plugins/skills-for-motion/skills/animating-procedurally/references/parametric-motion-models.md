# Parametric Motion Models

> **Load when:** turning a motion idea into explicit functions, parameters and state; designing the controls people will tune; moving a moving thing from one controller or representation to another; compiling causal relations into a timeline; or deciding whether a behaviour should be a procedural rule or a simulation.

Contents: the model; controls people can use; spaces, units and stages; state and handoff; relations to timing; rule or simulation; failure signatures; completion checks.

## Build the model from the behaviour, not the code

1. Write what changes, why, and what the viewer should read. Name the degrees of freedom that carry that read: amplitude, phase, frequency, spacing, count, attraction, damping, path shape, timing. Internal constants of the implementation are not controls.
2. For each control give a unit, a range, a default and the invariant it must not break. Write the range from the design's tolerances, with one counterexample just outside it that shows why the limit exists (a wobble so large the glyph stops reading, a stagger so long the last item arrives after the cut).
3. Separate three layers: design controls (a few, named for what they do), derived values (computed from controls, never set by hand) and solver settings (step, iterations, resolution; kept apart and reported). When two controls only make sense together, link them so one drives the other (stride from leg length, trail length from speed); independent knobs that can form invalid pairs will be found by the first person who tries.
4. Evaluate in dependency order: base geometry, derived spatial fields, temporal phase, deformation and secondary effects, render. A value that reads its own output in the same frame is a hidden cycle; route it through state carried from the previous frame (see `dependency-graphs-caching-and-versioning.md` via the root).
5. Fix the reproducibility policy now: which parts are seeded (and from what key), which are driven by input, which may vary run to run. Same parameters, seed and time must give the same frame when reproducibility is required.

Prefer a smaller set of strong controls to dozens of weak ones. If sensitivity testing shows a control changes nothing visible across its range, remove it; if a small change dominates everything, narrow its range or reparameterise it (a log scale for frequencies and stiffness is usually right).

## Controls people can use

A procedural system earns its keep when an artist can change it, compare the change and get back. Give every control:

- a useful range and a reset to its default;
- a comparison: the same frame with the change and without it, or two parameter files side by side;
- a debug view that isolates one contribution (only the noise layer, only the instance classes, only the warp vectors) so a problem can be located before it is fixed, and, where the procedure drives material channels (roughness, normal, displacement, opacity, wear), a view of each channel alone and one through the final colour processing, where a channel's problem can disappear or appear;
- an explicit precedence when values are set at several levels.

Resolve layered values with `scripts/procedural_motion_builder.py controls --input controls.json --output resolved.json`. The file declares controls (default, min, max, unit, optional link), layers in order (`global`, `group` with tags, `local` with ids) and instances with tags. The report gives each instance's effective value, the layer that set it (the debug view of precedence), clamps with a warning, and `--reset local` drops one layer to see what it was doing. `--compare other.json` lists every effective value that differs between two set-ups.

Decisions that belong here:

- **Families of controls.** Groups that share an optical or behavioural response (all stones, all foliage, all UI cards) share one control family with role variants; one-off controls per asset drift apart, and one global preset flattens real differences.
- **Bind by role.** Bind a value to the role it plays (accent colour, settle time for small elements, focal amplitude) and resolve the role per context, so a theme or format change keeps the relation. Bind colour as foreground and background pairs and check every pair that is actually used, including interpolated states.
- **Remap reversibly.** When changing how parameters are used (renaming, re-scaling, moving from per-instance to per-group), keep the old mapping recoverable and compare rendered states before accepting; a remap that changes behaviour is a design change, not a rename.
- **Layered scene opinions.** If the host composes layers (base asset, variant, shot override), the strongest layer wins. Decide whether a procedural control sits below or above shot overrides, write that order once, and keep it identical to the control precedence above, or a shot fix will be silently undone by a regeneration.

## Spaces, units and stages

- Convert coordinates, handedness, axes and units once, at the boundary where data enters the system, and apply the same basis change to positions, pivots and normals. Fixing objects one by one by eye leaves some converted twice.
- When a rule borrows physical meaning (gravity, mass, stiffness), calibrate it at the physical scale on one observable case, a drop, a bend or a flow, and rescale by dimension rather than nudging numbers independently.
- Parent transforms only where a change should propagate; keep local motion independently controllable and inspect the nested result after re-parenting.
- Assign each visual cue to the stage that can evaluate it best: geometry for silhouette, the procedural or simulation stage for motion and contact, shading for view-dependent response, compositing for image-space treatments. A cue stranded downstream (a 2D wobble standing in for a deforming silhouette) fails in motion.
- Specify an effect as one parameter set across its lifecycle: birth, forces, shape, edge, colour, timing, interaction with other elements and what holds it out. Tuning those separately produces an effect that looks right alone and wrong in the shot.
- Prove the uncertain part first with a small rig that isolates it (one joint of a procedural chain, one fold of a generated form, one interaction of two rules), then fold the result into the full system and retest there.
- When a rule generates deformation weights or influences, keep them non-negative and normalised per point, respect the receiver's influence limit, prune only with a stated error trade-off, renormalise what survives, and test the extreme poses.

## State and handoff

Procedural motion often changes representation mid-flight: a dragged object becomes inertial, inertia hands to a spring, a particle becomes a glyph, a trace becomes a field. Decide which continuity the read needs (position, direction, speed, identity cue) before choosing the receiving behaviour.

Run `scripts/procedural_motion_builder.py handoff --input state.json --output handoff.json`. The input gives the state (position, velocity, `velocity_units` per_second or per_frame, `fps`), an optional `transform` into the receiver's space (scale, offset, rotation_deg; velocity takes only the linear part) and a receiver:

- `inertia` with `decay_per_second` projects the rest point (position plus velocity over decay), picks the nearest `snap_points` and, with `settle`, hands the current state to a spring aimed at that snap;
- `spring` with `target`, `frequency_hz`, `damping_ratio` keeps the incoming velocity exactly (velocity jump 0); `velocity_units: normalised` reports the velocity as a share of the remaining distance for engines that want it;
- `tween` with `target` and a cubic-bezier `ease` reports the tween's start speed against the incoming speed and the `matching_y1_for_x1` that makes them equal.

A FAIL `velocity-jump` means the receiver restarted from rest; a WARN on a tween means the eased start does not match the incoming speed or direction. Fix by using the matching handle, a spring, or a deliberate visible accent.

Related decisions: a view replacement (navigation, a card becoming a page) is a handoff with persistent context; keep source and destination identity and only change what the read requires. Decide keyed or run-forward construction the way an animator decides pose-to-pose or straight-ahead: keyed when the arrival must land on a beat, run-forward when the path is discovered by the rule, and both when structure needs keys and detail needs evolution, watching for drift. For echoes and trails, keep a bounded history of past states with explicit sample age, count, spacing and decay, and check that the echo reads as motion rather than as extra copies.

## Relations to timing

When the brief is causal (the hit releases sparks, the sleeve follows the arm, the dust lands on contact), write the relations and compile them with `scripts/semantic_motion_compiler.py graph.json --output plan.json`. Its input (`assets/semantic-motion-graph.schema.json`) is checked by `scripts/_schema_check.py` before compiling. Relations: `after`, `emit_after` and `impact_after` start the target when the source ends (impact later than about 34 ms reads as a miss and is flagged); `follow_after` and `with` start relative to the source's start, for overlap and shared onsets. `must_end_by_ms` sets a deadline. The plan lists every start and end, the `critical_chain` that sets the total, deadline misses with the chain responsible, and the peak overlap.

## Procedural rule or simulation

A rule is cheaper, directable and exactly repeatable; a solver is needed when contact, stacking, material failure or continuum behaviour must read as physical. Choose per phenomenon:

| Phenomenon | Procedural stand-in is enough when | Hand to a solver when |
|---|---|---|
| Rigid contact, stacks, impacts | one authored impact with a canned bounce; contact is brief or hidden | many bodies touch, rest or stack; penetration or jitter would show |
| Breakage | a few pre-cut pieces released on a timed rule; the reading is "it broke" | fragment shape, direction and aftermath must follow the force and material |
| Cloth, strands, soft bodies | secondary sway driven by a lagged spring chain on a stiff silhouette | folds, collisions or attachment must hold through large motion |
| Grid smoke and fire, particle-grid liquids | noise-advected sprites or textures for distant or stylised volumes | buoyancy, mixing, splashes or interaction with objects lead the read |
| Particle-neighbourhood fluids, finite-element and material-point solids, projective and position-based dynamics | never as a substitute for their contact and volume behaviour | the shot depends on that behaviour; choose the solver for stiffness, deformation size and cost |
| Position-based constraints (keep length, keep inside) | a projection of positions after each procedural step, with order and iterations fixed | stiffness must survive changes of step or iteration count (time-scaled compliance) |
| Wet ink and paint spread | a pre-rendered spread mask advanced by a noise front | the spread must react to the stroke's wetness, paper and timing |
| A learned component | never as an unbounded replacement | give it one role (surrogate, residual, detail, estimator), the state it may change, a physical baseline to compare multi-step behaviour against, and a fallback outside the conditions it was tested in |

Keep the boundary explicit: procedural drivers feed the solver as fields, emitters and targets; the solver's cache comes back as an input node with its own key.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Changing one control breaks another | correlated controls exposed independently | link them, or expose the shared cause instead |
| A shot fix disappears after regeneration | control precedence differs from layer order | state one precedence and resolve with `controls` |
| Motion jumps when control passes to a new behaviour | velocity dropped or units mismatched (per frame vs per second, normalised) | run `handoff`; convert units at the boundary |
| Same seed, different result | unseeded draw, draw order changed, or hidden global | seed by key, not by order; declare every input |
| Values explode at some settings | unbounded control or invalid pair | clamp, reparameterise, or link the pair |
| Everything moves but nothing reads | controls tuned for activity, not for the stated read | return to the read; remove or quieten controls |

## Completion checks

- [ ] Controls have names, units, ranges, defaults, invariants and one counterexample each; derived values are not exposed.
- [ ] Precedence across global, group and local values is stated and resolved with `controls`; resets and comparisons work.
- [ ] Every representation change was run through `handoff` and the velocity jump is zero or intended.
- [ ] Causal timing came from `semantic_motion_compiler.py`, and deadline misses were resolved.
- [ ] Each phenomenon is assigned to a rule or a solver with the reason.
