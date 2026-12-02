# Rigid Bodies Collisions and Destruction

> **Load when:** simulating solid-body motion, collisions, stacking, constraints, fracture, destruction, contact and impact-driven events

## Model rigid mass properties

- Use mass, centre of mass and inertia consistent with geometry/material or authored stylisation. Take mass as material density times the volume of the closed collision proxy (`scripts/collision_proxy_builder.py` reports a closed mesh's volume, and `scripts/rigid_body_scale_check.py` returns the density from a mass and volume so it can be checked against the material), put the centre of mass at the volume centroid unless the object is deliberately unbalanced, and take inertia from the same proxy shape the solver collides with. A body that tumbles or rolls wrongly in a topple or roll fixture has the wrong inertia or centre of mass. Where the look calls for authored values, set them deliberately and record them as authored rules.
- Separate kinematic, dynamic and static bodies.
- Apply forces/impulses at correct points to generate translation/rotation.

## Solve contact with coherent rules

- Restitution, friction, rolling/spinning resistance, contact softness and solver iteration affect the perceived material.
- Use manifolds/continuous detection appropriate to shapes/speed.
- Stack stability and friction cones deserve dedicated testing.

## Design destruction/fracture

- Fracture topology, glue/constraints, activation thresholds, debris scale and secondary dust should support the intended event.
- Prefracture/procedural fracture should preserve hero silhouette before break.
- Limit tiny debris for performance/readability.

## Art-direct without breaking causality

- Guide impulses, constraint weakening, activation regions, or time-scaled events rather than teleporting fragments invisibly.
- Use caches/retiming carefully; changing time can alter contact read.
- Check safety/meaning when destruction depicts real-world harm contexts.

## Failure modes to catch

- Uniform mass regardless of size/material.
- Restitution/friction tuned independently until material becomes incoherent.
- Thousands of tiny fragments obscuring primary break.
- Art-directed fragment motion disconnecting from impact cause.

## Completion checks

- [ ] Mass/inertia/contact properties are coherent.
- [ ] High-speed/resting collision cases behave robustly.
- [ ] Destruction preserves causal event and hierarchy.

## Separate collision detection from contact response

For a rigid-body event, first decide whether and when shapes contact, then solve the response. Do not use penetration depth as a substitute for a missed time-of-impact event.

For fast motion:

1. use collision proxies that are stable at the intended scale;
2. test the swept interval or compute time of impact where endpoint overlap can tunnel;
3. advance to the contact time;
4. compute the contact normal and relative normal velocity;
5. apply the normal impulse required by the declared restitution and effective mass;
6. apply bounded tangential/friction response without exceeding the Coulomb limit used by the model;
7. advance the remaining part of the timestep and re-evaluate contact if needed.

`scripts/contact_toi_sweep.py` performs this sequence for a deliberately bounded sphere-sphere case with linear relative motion. It can return both TOI and a restitution/friction impulse response. It is not a general convex collision detector, rotational contact manifold solver or stacking engine.

For resting stacks and persistent contact, inspect manifold stability, friction direction, warm-start state and the distribution of impulses across contacts. A correct isolated impact does not prove a stable pile.

## Evolve fracture as a changing structural graph

Before release, a breakable object has fragment geometry plus connectivity. Give each breakable relation an identity and an explicit release condition based on the actual model, such as force, strain, impulse, damage or an authored event threshold.

Use `scripts/fracture_release.py` for a bounded connectivity study: it applies timed scalar loads to named breakable links, persists broken state and recomputes connected fragment groups. This is useful for release order and structural logic, but it does not generate fracture geometry or simulate the free fragments after release.

Check that the intact state has no interpenetrating fragment geometry or stored constraint error that produces an unintended explosion at activation. After a link breaks, preserve the body's current transform/velocity state into the free-body solve so release is a causal continuation, not a teleport.

## Diagnose penetration, jitter and failure to settle from the actual contacts

Calibrate one drop, one stack and one impact before adding scene complexity. When contact misbehaves, read the symptom against its usual causes before changing material values:

| Symptom | Likely causes | Probe |
|---|---|---|
| Fast body passes through a thin collider | discrete detection per step; collider thinner than travel per substep | compare travel per substep with collider thickness; enable continuous detection or swept TOI; thicken the proxy |
| Resting body sinks into the ground | contact softness or margin too large; too few solver iterations for the stack depth; mass ratio too extreme | isolate one body; vary iterations and contact softness separately; check the heavy-on-light mass ratio |
| Stack jitters or creeps | insufficient iterations; no warm starting; friction direction flipping; proxies with sharp coplanar faces | run the stack alone; raise iterations before stiffness; inspect contact points and normals per frame |
| Bodies never fall asleep | sleep thresholds below solver noise; constant tiny forces from fields or drag | log velocity magnitudes at rest; compare with the sleep threshold |
| Bodies explode on the first frame | initial interpenetration; stored constraint error; scale mismatch between proxy and render geometry | check intact overlaps at frame zero; test with gravity off; compare proxy and render bounds |
| Wrong bounce or slide character | restitution or friction tuned in isolation; rolling resistance missing; inertia from a mismatched proxy | drop and slide fixtures with the production proxy; compare inertia tensors |

Change one causal group at a time and keep the fixture as a regression test. A fix that only works in the hero shot is not a fix. The usual correction for each symptom: for sinking, reduce contact softness or margin first, then raise iterations for deeper stacks, then rebalance an extreme heavy-on-light mass ratio; for bodies that never sleep, raise the sleep threshold above the measured resting velocity noise and remove the constant tiny force from fields or drag acting on resting bodies; for a first-frame explosion, separate the overlapping proxies at frame zero and clear stored constraint error; for the wrong bounce or slide, set restitution and friction together on the drop and slide fixtures with the production proxy and correct the proxy inertia. Rerun the drop, stack and impact fixtures after each change.

## Choose collision proxies by the contacts that must read

The collision proxy decides where contact happens. Choose it by what the shot must show at contact, not by what is cheapest:

- **Primitives** (sphere, capsule, box) are fastest and most stable for stacking and rolling, but fill concavities and corners.
- **A convex hull** follows the outer shape but bridges every concavity: handles, cups, gaps and the inside of a bend.
- **Convex decomposition** keeps the main concavities with several convex pieces. Use it when contact inside a concave region matters.
- **A mesh or signed-distance collider** follows detail but is slower, needs thickness for thin parts and is weaker for dynamic-dynamic contact in many solvers.

Use `scripts/collision_proxy_builder.py` on the source OBJ. It builds the convex hull (optionally written as an OBJ) and reports how much volume the hull, box and sphere add over a closed source mesh. A large added-volume ratio means contacts will happen early or on empty space in concave regions. The ratios show the trade-off; they do not pick the proxy. The geometry-preparation reference covers decomposition, thickness and proxy validation in more detail.

## Design a readable material failure

Before simulating destruction, decide what the viewer must understand about the object as it breaks:

1. separate the **outer surface**, the **internal structure** and any **expelled matter** (dust, splinters, liquid, sparks), because each has different shape, colour, texture and reflectance;
2. relate the break pattern to the applied action and the material: a glancing blow peels, a point impact radiates, grain splits along its direction, and a hinge tears at its fastener;
3. place breaks where the object's real load paths, joints and fasteners would fail, not in a uniform Voronoi scatter;
4. give the interior material its own look (fresh wood, exposed rebar, inner foam) so the cut-away reads as the inside of this object;
5. keep the relevant damage through the aftermath: cracks, missing pieces, dust settling and debris at rest;
6. simplify to the reading the shot needs. A few large, legible pieces with secondary debris usually read better than thousands of identical fragments.

`scripts/fracture_release.py` tests release order on the connectivity graph. Fragment geometry and interior surfaces come from the fracture tool you use, which should be asked for fragment meshes with the interior faces marked; expelled matter such as dust, splinters or sparks is built as particle or volume effects (see `references/particles-emission-and-populations.md` and `references/fluids-pyro-and-volumes.md`).
