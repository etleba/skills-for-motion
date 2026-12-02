# Physics-Driven Performance

> **Load when:** simulated contact, secondary dynamics, soft deformation, force fields or physically integrated motion materially affects a character's acting, weight or controllability.

## Decide what physics is allowed to own

Start from the performance beat. Separate state that must remain authored from state that may be simulated.

Typical authored invariants include gaze, contact timing, a hero silhouette, a gesture accent, an exact impact beat or a required recovery pose. Physics can own secondary cloth, hair, flesh, loose props, debris or portions of root/body motion only when those degrees of freedom do not erase the intended performance.

Use four control modes deliberately:

- **fully keyed:** the performance relationship is too specific to delegate;
- **keyed driver plus simulated response:** common for hair, cloth, flesh and attached props;
- **simulation with authored constraints/objectives:** useful when physical interaction is central but event timing or shape must remain directed;
- **simulation as reference:** solve or record the physical response, then animate a clearer stylised version.

A plausible simulation that misses the acting beat is not a successful character solution.

## Calibrate scale before tuning personality

Establish physical units, gravity, characteristic body/prop dimensions and time scale before changing stiffness, damping, friction or mass. Test a small representative case such as a drop, bend, contact or swing. If scale is wrong, parameter tweaking can create values that only compensate for the wrong units. For cloth or hair, calibrate on a swatch or a single strand first and change one property at a time (stretch, bend, shear for cloth, damping, attachment, then collision), replaying the same drop or swing each time so each change has one cause. If the final cloth or hair is simulated on a coarse stand-in (guide strands, a low-resolution cloth), transfer its bulk motion to the render mesh or hair and check that the silhouette and contacts survive the transfer.

Relate parameters rather than tuning them independently. For character work, especially inspect:

- body/prop mass and inertia against acceleration and impact;
- attachment stiffness and damping against lag and settle;
- cloth/hair thickness, bend/stretch resistance and collision scale;
- contact friction/restitution against foot, hand or prop behaviour;
- timestep/substeps against the smallest fast-moving feature.
## Use forces as performance causes

A force field should have a declared spatial frame, direction and falloff. When several forces act, inspect their resultant rather than animating each effect independently. Ramp influence around the intended event so a field does not begin affecting the character before the scene establishes its cause.

For ballistic or free-flight action, author or solve from initial position, release velocity and acceleration assumptions, then connect takeoff, apex, impact and recovery to the body's internal movement. A physically correct centre trajectory can still look weightless if the pose, rotation and impact response ignore the force history.

## Build contacts before secondary polish

Use collision proxies appropriate to the visible event. Calibrate contact scale with a simple drop, stack or impact before relying on a complex scene. For planted character contacts, the important performance questions are penetration, sliding, support transfer, response timing and how the body absorbs/releases the force.

Fast or thin contacts can pass through between endpoint samples. When that failure matters, use swept collision or time-of-impact reasoning rather than simply raising stiffness after a missed collision.

Contact constraints can be hard requirements while follow-through, compression amplitude or settle timing remain softer preferences. Keep that difference explicit when art-directing a solver.

## Choose soft-body and constraint methods by what the performance needs

Character deformation systems differ in what they make easy to control:

- **mass-spring or strand systems:** direct for simple secondary chains but resolution and stiffness can be coupled;
- **PBD:** useful for robust geometric constraint projection and interactive control;
- **XPBD:** adds time-scaled compliance so softness does not change arbitrarily with timestep or iteration count;
- **projective dynamics:** useful when the deformation energy fits local projections plus a coupled global solve, as in cloth or soft bodies built from local elastic constraints that need a fast, stable, directable response; its implicit update adds numerical damping, so check overshoot and settle against the authored beat, and expect a rebuild when stiffness or connectivity changes mid-shot (a release, a tear), so make such changes at declared moments;
- **FEM:** appropriate when constitutive material response and element deformation are important, such as flesh or rubber whose bulge and recovery must follow a particular material; set stiffness in physical units that match the scale you calibrated, keep elements well shaped and fine enough where the body bends, and halve the element size on a test pose to see whether the bulge, crease or settle changes;
- **implicit integration:** useful for stiff systems where explicit steps would need to be impractically small.

Character does not need to implement every solver internally, but it must choose the representation according to the required contact, deformation and control behaviour rather than treating all simulated secondary motion as the same spring. To choose, start with the simplest representation that keeps the beat (a damped follower or mass-spring chain for a tail or antenna), move to PBD or XPBD when the shape must keep its lengths or avoid penetration, to FEM when the material's own response (how flesh bulges, how rubber recovers) is the acting, and to projective dynamics when local elastic constraints need a fast, stable solve; change method only when the simpler one fails a representative action, and note which beat forced the change.
## Treat integration as part of the motion model

Changing numerical integration can change damping, phase and energy, so do not treat the integrator as invisible plumbing when its artefacts reach the performance.

- Explicit Euler is simple but can gain energy or become unstable as stiffness/time step increases.
- Semi-implicit Euler often behaves better for simple mechanical motion because velocity is updated before position.
- Verlet-family stepping is useful where position trajectories and stable conservative motion matter.
- RK4 can provide accurate explicit integration for smooth derivative models, but it does not solve discontinuous contact by itself. Choose its step by running the same motion at the production step, at half of it and, if those differ, at a quarter, and keep the largest step whose phase, peak and settle match the smaller ones; where an exact answer exists (a damped spring has one), compare against it across the stiffness and damping values the character uses, since the stable step shrinks as stiffness rises. Treat a contact or any other discontinuity as an event: step to the event time, apply the response and restart from the new state rather than integrating through it, and sample the state at the frame times, since that sampled trajectory is what is played.
- Implicit methods trade a nonlinear/linear solve and numerical damping for stability on stiff systems. Stop the implicit solve when the remaining error (the change between the last two iterates, or the residual) is small enough that tightening it no longer changes the motion, and cap the iterations so one bad frame cannot stall the run; then compare against a small-step explicit run of the same motion and read off the damping (lower peaks, faster settle) and the phase shift (peaks arriving late) that the implicit update added. If they flatten the intended overshoot or move the beat, shorten the step or reduce stiffness.

When an integrated secondary channel must match an authored beat, compare smaller steps/substeps and inspect phase, peak amplitude, settle and contact timing. Do not tune an unstable coarse solve until it happens to hit the desired pose. If an explicit channel gains energy or blows up as stiffness rises, switch to semi-implicit Euler or shorten the step before touching material values; use Verlet for position-driven chains and cloth where a stable, near energy-conserving path matters.

## Diagnose the constraint system before changing material values

When a simulated appendage or contact behaves incorrectly, inspect the constraint graph: invalid endpoints, disconnected regions, duplicate/conflicting constraints, high-degree clusters and order-sensitive convergence. A local jitter may be a graph or contact problem rather than evidence that the whole material needs more damping.

For PBD/XPBD-style systems, keep iteration count, timestep and compliance relationships explicit. If increasing iterations changes the apparent material, determine whether that is expected from the formulation or evidence of a parameterisation error. Each PBD or XPBD step predicts positions from velocity and forces, projects the constraints for the chosen number of iterations, then sets velocity from the corrected positions. Project the constraints that must hold (contacts, pins, attachments) last in each pass, or weight them more, so the visible result honours them, and raise the iteration count only until the beat and silhouette stop changing: under plain PBD more iterations stiffen the material, while under XPBD they should only converge it.

## Art-direct through bounded objectives

When a physical response must hit a performance target, expose a small set of meaningful controls and define the objective in terms of the visible event: impact time, compression, arrival, settle, contact position, silhouette or trajectory.

Keep hard requirements separate from preferences. Search or optimise within bounded parameter ranges and inspect alternative feasible responses rather than accepting one numerical minimum blindly. Contact and discrete events can make gradients unreliable; use derivative-free search or manual bracketing where the response is discontinuous.

If a learned component drives or corrects physics, give it a bounded role such as residual, estimator or controller. Compare multi-step behaviour against the physical baseline and target performance, and fall back to the higher-fidelity model when perturbations move outside the learned operating region.
## Failure signatures and recovery

- **Secondary motion changes personality when FPS changes:** inspect timestep/integration and compliance before retuning visual amplitude.
- **Foot/contact jitter:** isolate contact geometry, solver scale and constraint graph before adding global damping.
- **Hair or cloth ignores the acting accent:** reduce solver ownership around the beat, strengthen the keyed driver or add an authored constraint/objective.
- **Soft body looks correct in isolation but destroys silhouette:** move the constraint or deformation target upstream to the performance invariant.
- **Fast limb tunnels through geometry:** use swept/contact-time reasoning or more appropriate collision sampling rather than only increasing stiffness.
- **Optimised motion hits the target but looks dead:** the objective omitted performance structure. Add timing, shape or secondary terms and compare feasible alternatives.
- **Learned correction drifts over time:** reduce what the learned component may alter, shorten rollout or return to the physical solver outside its supported region.

## Deterministic aids

- `scripts/body_mechanics_lab.py` measures centre of mass, support margin and contact sliding from authored body tracks.
- `scripts/contact_phase_audit.py` finds contact stretches in sampled point tracks (a point is in contact while its third coordinate, the height, is at or below `contact_height_threshold`, 0.03 by default, so set it in your scene units) and measures planar drift inside each; it takes no declared phases.
- `scripts/pose_motion_metrics.py` reports joint speed, acceleration, jerk and contact sliding for sampled 3D performance data.
- `scripts/performance_animation_builder.py` can generate simple keyed breakdowns (`breakdowns`), accents (`accent`), follower motion (`secondary`) and walk blocking (`walk`) for comparison, but it is not a general dynamics solver.

## Completion checks

- [ ] Physics ownership is bounded by explicit performance invariants.
- [ ] Scale, units and timebase are established before tuning material or solver values.
- [ ] Contact, support and event timing survive the chosen simulation method.
- [ ] Integrator/substep changes do not silently redefine the intended performance.
- [ ] Soft/secondary dynamics preserve silhouette and primary action.
- [ ] Art-directed objectives distinguish hard event requirements from softer preferences.
- [ ] Learned or approximate dynamics have a clear fallback when they leave their supported operating region.
## Make material failure part of the performed consequence

When a character or prop breaks, tears, sheds material or exposes an internal structure, preserve the action that caused the failure and the state that follows it. Separate outer surface, supporting structure and expelled matter so fragments do not become undifferentiated decoration.

Relate break direction, mass, texture and secondary motion to the applied force and the object's construction. Keep important damage visible through the aftermath when it changes what the character can do or what the audience understands. If the fracture system produces a spectacular result that obscures the cause, simplify debris and restore the performance hierarchy.
