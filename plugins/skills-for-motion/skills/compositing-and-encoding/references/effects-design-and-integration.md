# Effects Design and Integration

> **Load when:** designing an effect (smoke, fire, sparks, liquid, debris, a material breaking, glitch, ink bleed, type emerging from particles) that must live in a shot; deciding where a look belongs (geometry, shader, light, effect or comp); receiving passes from a renderer or simulation; protecting a face, a hand or a contact from an effect; choosing between capture, simulation and a hybrid; budgeting cost; building an integrated test.

## Contents

- Specify the effect as a whole
- Where each cue lives
- Plan from the target image and test early
- What a compositor asks of simulations and renders
- Protect what must stay legible
- A material that fails on screen
- Type, ink and particles
- Medium, cost and restraint
- Failure signatures and corrections
- Completion checks

## Specify the effect as a whole

An effect that looks right alone often fights the shot. Before building, write its lifecycle (how it starts, peaks and ends), its forces and sources, its shape, its edge behaviour (hard, soft, ragged), its colour, its timing and rhythm, how it interacts with the subject and the set, and what it must not cover (the holdout assumptions). These settle together: the edge softness must agree with the lighting and lens, the colour with the grade, the timing with the cut and the performance. `assets/compositing-and-encoding-production-template.md` has a place for each. When the look is already defined by a target frame or plate, read these values from it (decompose the target, below) instead of writing them fresh; for a small accent that touches nothing, the timing, colour and holdouts are enough.

## Where each cue lives

Every stylised or physical cue can live in base geometry, displacement, groom, shader, light, an effect or the composite. Assign each by what it needs:

- **Attachment.** Does it have to stay on the surface through deformation (geometry, shader), or only on screen (comp)?
- **View dependence.** Does it change with camera and light (shader, light), or is it the same from every view (comp, texture)?
- **Data needs.** What does the cue need (normals, depth, IDs, motion vectors, a holdout)?
- **Control.** Who must be able to change it late, and how fast does a change come back?

Place a form in geometry, displacement, groom, shader, line or comp according to its effect on silhouette, contact, deformation, view and appearance. Move critical structure upstream when a fragile downstream treatment cannot preserve it, and do not strand a look in one downstream layer when it must survive a change of shot. A cue that has to be right everywhere should be built where it cannot be lost.

## Plan from the target image and test early

- **Decompose the target.** Break a representative target image into the binding visual relationships and controllable layers, with the animation method, colour interpretation, resolution and camera coverage each needs. Reconstruct a flattened target (a paint-over, a generated frame) as production elements so layers, brush marks, overscan and depth stay editable, and pair it with timed type and transition studies so a still does not hide impossible motion. Rebuild a flattened target only when the shot will move, change or be revised; a target that only sets mood stays a reference. The failure is a feature that exists only in the flat target (a painted highlight, a generated detail) and breaks or vanishes when the camera moves or the frame is re-rendered: rebuild it as its own layer with overscan, then check by flattening the rebuilt layers against the target (`quality_metrics.py diff --before target.png --after rebuilt.png`) and by playing the camera range.
- **Render the downstream treatment early.** During asset and animation work, view a representative version of the final treatment with the real data and the override controls, so decisions are made on an image like the finished one, not on a flat preview. When the full treatment is too slow for every review, use a cheaper version of it that keeps the cue being judged (lower resolution, fewer samples) and check it against one full-quality frame. The failure is a choice approved on the flat preview (a colour, a line weight, a texture scale) that breaks or vanishes once the treatment is applied: re-approve that choice through the treatment and keep the treated preview in review from then on.
- **Build the test progressively.** Make a short integrated test from blockout through motion, material, light, effects, composite and delivery, choosing difficult representative interactions (a contact, an occlusion, a fast move, a cut). Translation uncertainty is hidden by isolated assets and shows up here.
- **Expose useful controls.** Ranges that mean something, resets, side-by-side comparisons, debug views and an explicit order of local and global overrides, so someone can diagnose a frame without rebuilding it.

## What a compositor asks of simulations and renders

Simulations and renders reach the composite as frames and passes. The simulation Skill owns how to build them; this is what to ask for and how to test it here.

- **Passes and conventions.** Colour, alpha, emission, depth, motion vectors, object or material IDs and holdout mattes, each with its alpha convention, colour space and frame range stated in the stack's input contract (`assets/layer-render-manifest.schema.json`). Verify each with `alpha_composite.py check`, `sequence_qc.py frames --expect FIRST-LAST` and `sequence_qc.py manifest build` before compositing.
- **Macro event first, detail second.** For smoke, fire, liquid and debris, judge broad shape and timing on a cheap preview, then add turbulence, shading and secondary detail. If the macro event is wrong, more detail only buries it.
- **Particle events.** Ask for the birth and death schedule (bursts, rates, lifetimes), the identity of particles through recycling, and the live population over time; check that the visible count and appearance support the event the shot needs.
- **Contact, breakage and cloth.** Calibrate one drop, stack or impact before adding scene complexity and check penetration, jitter and settling in the actual contact; breakable objects need fragment geometry, connectivity and explicit release conditions, with pre-break motion preserved and no stored energy that explodes the debris; flexible material is calibrated on a swatch or strand, separating stretch, bend, shear, damping, attachment and collision, then transferred to the render representation without changing the silhouette or contact.
- **Fluids and fields.** Grid, particle-grid (FLIP), kernel-particle and material-point methods differ in resolution, dissipation, particle loss and boundary behaviour: compare stability and surface reconstruction as resolution changes, and check boundaries and cell size against the macro event before detail. Ask for a grid method for smoke and fire, particle-grid or kernel-particle for splashing liquid, and material-point for material that piles, yields or tears (snow, sand, mud, dough). For a kernel-particle liquid, check the reconstructed surface for grain and for gaps at walls, which mean the kernel radius is too small for the particle spacing or the boundary is under-sampled; for a material-point result, check that it holds its shape under load and breaks only where the action breaks it, since the wrong material behaviour shows as melting or as unbreakable rubber.
- **Fitted parameters.** When physical parameters or controls were fitted to trajectories, events or rendered results, check that the variables were bounded, the objectives decomposed and ambiguity (several parameter sets giving the same picture) was tested, and that held-out frames match; use derivative-free evaluation where the outcome is discontinuous.
- **Learned components.** A surrogate, residual, detail model, estimator or controller needs a stated role, a bounded set of state it may change, a comparison with the physical baseline over several steps under the real operating conditions, perturbation tests and a fallback outside its supported range.
- **Look across views.** A volume stylisation learned from one camera fails away from it; constrain it across several views and reuse the stylised volume in the scene, then check the shot's actual camera range.

## Protect what must stay legible

Effects must not cover the performance. Protect expression, the contacts of an action and the gaps that carry identity with spatially and temporally controlled emission, density, masking and compositing adjustments, then inspect the final moving composite, not the effect alone.

- Build the holdout as a matte layer (the face, the hand, the contact patch), key its softness, and use it inverted as a matte on the effect layer in a stack (`"matte": {"layer": "face", "use": "alpha", "invert": true}`), so the effect fades near the performance and returns away from it.
- Keep glow, fire and light passes as emission (`alpha_composite.py over --emission`), so they add light without hiding the face.
- Lower the effect's density or brightness at the key moments (the beat, the line of dialogue, the contact) with keyframes, then restore it. Reduce graphic accents during the performance and insert lower-density intervals so strong events regain contrast; novelty that never rests suppresses emotion and tires the viewer.

## A material that fails on screen

When a material breaks, burns or melts, separate the outer surface, the internal structure and the expelled matter, and relate break shape, direction, mass, texture and reflectance to the object and the applied action. Preserve the relevant damage through the aftermath. Simplify anatomy or construction to the shot's required reading instead of scattering undifferentiated fragments. In a composite this is several layers: the intact shell, the interior revealed, the main fragments, small debris, dust or smoke, each with its own motion, matte and (where needed) holdout, so each can be timed and graded separately. Check the break at playback speed and on a contact sheet of the encoded clip (`sequence_qc.py inspect --input break.webp --contact sheet.png`): shell, interior and debris should read as separate at a glance, the break should start where the action strikes, and the damage should still show in the last frames of the aftermath.

## Type, ink and particles

- **Type from particles or fluid.** Plan when a word becomes identifiable, how it transforms and where readable attention recovers or passes on. Delayed recognition and bounded illegibility need a known recovery point and enough supporting information; give the clustering a defined period of recognisable shape and a stable reading or terminal state, and test the material motion against the actual word silhouette and exposure (`sequence_qc.py inspect --contact`). Where sound drives ornament and letter emergence, make the vibration pattern and the particle motion share one cause, and control the transition from abstract pattern to readable title.
- **Ink bleed.** For wet-ink spread in an image-space treatment, evolve the ink coverage over time: for each frame blur the coverage with a sigma that grows (`composite_effects_builder.py filter --mode blur`), re-threshold with a soft ramp (`matte_extract.py key --method luma --inner 0.2 --outer 0.5`), and composite as transparent ink (`stylise_treatments.py pigment --space ink`). The controls are spread per frame, softness of the threshold and ink density. It is a controllable approximation, not a fluid simulation; use a simulation where the bleed must follow fibres or interact with objects.

## Medium, cost and restraint

- **Capture, simulate or hybrid.** Compare practical capture, simulation and a hybrid on the texture that defines the look, control, variability, setup, cleanup, rendering and edit needs, instead of choosing by habit. If no usable source exists, shoot replacement plates to a controlled recipe and process and composite them into the look.
- **Assign changes of medium to the story.** A change of technique should mark a narrative development; remove one when its complexity hides the progression.
- **Cost.** Measure render time, memory, compile time, textures and extra passes under representative worst conditions, then build cheaper baked, cached, culled or simplified tiers that keep the necessary cues. Long frame jobs should be resumable (`frame_export.py batch`).
- **Fix the perception, not the technique.** Compare specialist implementations, including a cheaper one, against the same intended perception and the preserved constraints, and judge them in the actual composite or sequence. An art-direction demand is rarely tied to one expensive technique.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| effect looks right alone, wrong in the shot | edge, colour or timing not matched | respecify as a whole, test in the shot |
| look disappears when the shot changes | cue stranded downstream | move it to geometry or shader |
| fire dims the face | glow composited as an occluding layer | emission layer and a face holdout |
| debris scatters as undifferentiated fragments | no hierarchy of shell, interior, debris | separate layers with their own motion |
| render finished but too slow | no cost tiers | baked, cached or culled tiers keeping the cues |
| effect never rests | no lower-density intervals | lower density at key moments |

## Completion checks

- [ ] The effect's lifecycle, forces, shape, edge, colour, timing, interactions and holdouts were written together.
- [ ] Each cue lives where it can survive the shot.
- [ ] Passes arrived with their alpha, colour space and frame range stated and checked.
- [ ] Faces, hands and contacts are protected by holdouts and emission, and the final moving composite was inspected.
- [ ] Cost was measured at worst case, and the cheaper tiers keep the needed cues.
