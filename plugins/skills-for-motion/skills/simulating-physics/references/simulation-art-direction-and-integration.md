# Simulation Art Direction and Integration

> **Load when:** taking a technically plausible simulation through art direction, compositing, camera, timing, retakes and final shot integration

## Define the authored event

- Specify desired cause, timing, spatial region, material response, hierarchy and final/settled state before tuning solver values.
- Use simulation where emergent coupled dynamics add value; use authored/procedural motion when exact graphic control is primary.
- Keep primary action readable before secondary physical detail.

Write the effect as one specification, because its parts depend on each other: its lifecycle (birth, build, peak, decay, rest), the forces that cause it, its shape and edge character, colour and emission, timing against the beats, what it interacts with, and which elements hold it out or are held out by it. An effect designed as an isolated element often fights the shot it is placed in.

## Choose the medium before the solver

Compare the realistic routes on what the shot needs: the defining texture, how much control the director needs, how much variation and accident is wanted, setup, cleanup, render cost and how often the edit will change.

- **Practical capture** gives real texture and accident for free, but limited control and costly retakes.
- **Simulation** gives coupled, controllable dynamics and retakes, at solver and render cost.
- **Authored or procedural motion** gives exact graphic control and is cheapest to change.
- **Hybrids** usually win: key or capture the hero element and simulate the secondary response, or simulate the bulk and hand-place the focal pieces.

Also compare a cheaper implementation that keeps the same perceived effect: a 2.5D card, a cached loop, a procedural field or a smaller domain. Judge it in the actual composite. An expensive simulation is justified only by a difference the viewer can see.

## Prototype at low cost

- Use proxy geometry/coarse resolution/simple constraints to prove scale, timing, collisions and control handles.
- Identify which parameters materially affect the desired event.
- Test boundary/extreme cases early.

Build one short integrated test early, from blockout through simulation, lighting, comp and delivery format, on the hardest representative interaction rather than the easiest shot. Isolated asset tests hide translation problems: a liquid that looks right alone can read wrong against the plate's grain, blur and colour.

Probe the system above and below its normal magnitude and across compressed and stretched timing: twice the impact speed, half the mass, a 2x retime. Note the first thing that breaks and whether the shot could hit that range. Then combine the extremes that plausibly interact, such as a fast impact in slow motion or a light body under strong gravity, and write down the first function lost, the cost that grows fastest and the range that still works. If the shot can reach the failing range, change the construction (collision proxy, constraints, solver formulation, resolution or the authored motion) and probe again; if it cannot, record the usable range as a limit of the setup.

## Guide coherently

- Use forces, constraints, rest-state edits, guide velocities, activation, optimisation or hybrid learned residuals according to the solver.
- Preserve causal contact/momentum unless intentionally stylised.
- Bound artistic interventions and document nonphysical rules.

Expose a small set of meaningful controls with useful ranges, a reset to the calibrated value, a side-by-side comparison and debug views (velocity, density, contacts, constraint error). Make local overrides take precedence over global ones explicitly, and keep their regions visible. Scatter-driven setups (debris placement, emission density, surface breakup) use authored density masks, exclusions and clusters, with explicit local placements in the focal area. Give each prototype its own scale and orientation ranges, seat pieces on or against the surface they touch, and let placement follow local conditions (wet, sheltered, windward). Compare the result with a sparser version and with a hand-placed focal area, and keep the sparser one if the shot reads the same.

## Hand moving state between animation and simulation

Most shots switch between keyed animation and simulation at least once: an animated hand releases a simulated ball, or a simulated cloth hands back to a keyed pose. At each switch, decide which continuity is required (position, direction, velocity, angular velocity, contact state, deformation) and transfer it explicitly. Convert coordinate spaces and units at the boundary. A handoff that copies position but zeroes velocity produces a visible hitch; one that switches with an active contact produces a pop.

For a hand-off from simulation back to animation, blend from the simulated state to the keyed pose over enough frames to hide the change, or key the animation to start from the simulated end state. Choosing between keying the hero beats first or running the simulation straight through is the same decision animators make between pose-to-pose and straight-ahead work. Use structured keys where timing is fixed, simulation where discovery is welcome, and a hybrid where a fixed beat needs evolving detail. In the keyed-first route, fix the beat times and the spacing into and out of each beat before the simulation fills the gaps. In a straight-through run, compare each beat's arrival and the settled state with the authored event as the run proceeds, not only at the end, because small early differences accumulate; when a beat slips, key or constrain that beat and rerun from the latest restart checkpoint before it rather than retuning the whole setup.

## Correct a cache without breaking it

Some notes are cheaper to fix on the baked result than by resimulating: a fold that clips a prop on three frames, or a strand crossing the face in one shot. Apply such corrections non-destructively, as a layer on the cache with a defined spatial falloff, a temporal falloff (ease in and out over frames) and a camera scope. Check the entry and exit frames, the neighbouring frames and anything downstream that reads the corrected geometry. If the same correction keeps coming back across shots, fix it upstream in the asset, rig or simulation setup.

## Protect performance and contact from effects

Effects must not swallow what the viewer has to read. Use emission masks, density limits, holdouts and comp adjustments controlled in space and time to keep faces, eyelines, contact points and key silhouettes clear at the beats where they matter. Re-check in the moving composite, because a clear frame can still flicker across the face in motion.

## Integrate the render

- **Motion blur:** render blur from the cache's velocities or subframe samples over the real shutter interval. Velocities must be in the delivered time base, so a retimed cache needs its velocities scaled (see the caching reference). Topology-changing caches (fracture, meshed liquids, reseeded particles) cannot interpolate vertices between frames; use per-point velocity attributes.
- **Contact cues:** at contact and release, the shadow, occlusion and converging contours that sell touch must appear exactly when the simulation touches and disappear when it separates. A contact shadow that lingers after a bounce makes the object look stuck.
- **Volumes:** separate simulation noise from render noise. Flicker in a volume can come from the solver (unstable density), from sampling (too few volume steps or samples), or from the denoiser changing between frames. Probe each separately before adding samples everywhere.
- **Alpha and compositing:** composite volumes and particles over the plate with correct premultiplied (associated) alpha. Emission and other additive light can exceed the alpha coverage, so keep emissive passes separate rather than unpremultiplying them. With associated alpha the over is the foreground colour plus the background times one minus the foreground alpha. If a pass arrives with straight alpha, multiply its colour by its alpha first; when a straight output is needed, divide by alpha only where alpha is above zero and leave zero-coverage pixels at zero. Scale, blur and average subframe samples on the premultiplied values, or soft edges fringe, and check a soft-edged frame over a dark and a light background for a halo. Hold out and match colour space, grain and blur to the plate.
- **Displacement warps:** heat haze, liquid refraction and shockwaves can be driven by the simulation's own fields (temperature, velocity, density) as a screen-space displacement. Set its amplitude in pixels at delivery resolution, decide what happens at frame edges and occlusions, and protect landmarks that must stay readable.
- **Plate motion:** when the simulation must match motion in a live-action plate, optical flow can estimate image motion. Check occlusions, weakly textured areas and inconsistent vectors before driving anything with it. Apparent image motion is not the object's true 3D velocity.
- **Frame sequences:** export simulation renders as an ordered sequence with known canvas, alpha interpretation and frame durations, and check decoded frames after any format conversion. Convert once, from the highest-precision master render, and keep the master: where a target format has lower bit depth, a different colour interpretation or no alpha, write a separate output for it and record which alpha each file holds (premultiplied as rendered, or straight); resample only when the canvas differs, once, and never unpremultiply an emissive pass to make it fit. Decode every output and compare its canvas, alpha coverage and a soft-edged volume frame against the master; hand format and profile conversion beyond this to the compositing Skill.

## Derive look from the simulation's history

Simulations know where things touched, flowed, heated and wore. Export that history as masks, such as wetness from fluid contact, scuffs from collision impulses, soot from temperature or flow direction from velocity. Drive surface changes with them: related changes, of different strength, across several material channels. Orient grain, streaks and fibres along the simulated flow or deformation, rather than a fixed texture direction that slides against the motion. For simulated hair and fur, keep the groom's clump hierarchy and gaps through the simulation, so the silhouette and internal structure survive motion. Carry the per-clump attributes the look depends on (clump ID, colour variation, root-to-tip parameter and tip transparency) on the strands through the simulation, so colour and transparency stay with their clump and the shader still reads the simulated tangent for its highlight; the light response itself is set in look development. Judge the simulated groom against the rest groom in motion, with silhouette, internal gaps and clump sizes together.

Learned or stylised treatments of simulated volumes must stay consistent across camera views. Constrain the stylisation with several views of the same volume, then reuse the stylised result in the scene. A treatment matched to one camera breaks when the camera moves.

## Budget cost where the viewer looks

Measure render time, memory, cache size and simulation time under the worst representative conditions. Then build cheaper tiers (lower resolution away from camera, cached loops for background elements, culling outside the frustum, baked lighting for distant volumes) that keep the cues that matter. Spend fidelity on focal interactions and recognisable shapes, not evenly across the frame.

## Loops and physical displays

A simulation loop must be built, not hoped for: use periodic forcing with an explicit period, or blend the end state into the start over an overlap, then check position and velocity across the seam. When several periodic drivers act together (a gust cycle, a wave, a vibrating emitter), make the loop a whole number of each driver's period, so its length is their common multiple, and a whole number of frames at the delivery rate; pre-roll until the response repeats from one cycle to the next before cutting a cycle, since a damped system takes time to forget its starting state; where the common multiple is too long to deliver, retime the drivers onto a shared period, or in a realtime piece let them run out of step on purpose. A seam that jumps in position or velocity means a period that does not divide the loop or a transient still inside the cut. When simulated frames feed a physical cyclic display, such as a zoetrope or a strobe-lit sculpture, choose the phase count, cycle rate and registration with the viewing mechanism: the phase count is the number of views it gives per turn (one slit or one strobe flash per phase), the simulated cycle must close over exactly that many phases (check the seam as above), and the cycle rate follows the turntable or strobe speed. A strobe flashes far more than three times a second, so show it only in a stated, warned context. On the prototype, mark one phase and watch it from the intended viewing position; a mark that creeps or doubles means the phase spacing, the rate or the registration is off, so correct that one and watch again. Prototype the optical arrangement before committing to the full set of physical phases.

## Integrate and approve

- Review final camera/light/material/motion blur/edit/audio context.
- Version exact approved cache and invalidate downstream on resim.
- Use deterministic checks for solver/cache mechanics and perceptual review for art direction.

Before calling the shot final, decide the order of operations explicitly. Retiming before simulating is not the same as simulating then retiming, and grading before compositing a volume is not the same as grading after. Where order changes the result, test both orders on a representative frame range. Record the chosen order and the exact cache, version and parameters that were approved.

## Failure modes to catch

- Hero sim tuned before event/blocking works.
- Simulation used where a simple curve would be clearer.
- Hard overrides break continuity/contacts.
- Final comp silently uses a different cache.
- Velocity zeroed at an animation-to-simulation handoff.
- Motion blur from unscaled velocities after a retime.
- Effects covering faces or contacts at a key beat.
- Contact shadow or occlusion out of sync with the simulated contact.

## Completion checks

- [ ] Simulation is justified by desired emergent behaviour.
- [ ] Coarse proof establishes event/control before high-res.
- [ ] Exact approved cache is traceable downstream.
- [ ] Handoffs between animation and simulation preserve the required continuity.
- [ ] Blur, contact cues, alpha and volumes are checked in the moving composite.
