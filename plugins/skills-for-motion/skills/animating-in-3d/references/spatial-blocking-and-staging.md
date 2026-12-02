# Spatial Blocking and Staging

> **Load when:** blocking objects, sets, proportions, depth layers, negative space, scale references, or readable three-dimensional composition before detailed animation

## Block with proxy geometry

- Establish scale, subject placement, camera, entrances/exits, interaction distances, depth layers and major occlusion before detailed modelling/look.
- Use simple forms to make spatial relationships obvious.
- Keep world units consistent with camera/simulation expectations.

## Protect the shot read

- Stage silhouettes, focal hierarchy, negative space and contact lines through key temporal states. Draw the action's force, base and gaze lines over a frame of each key state, and move or subordinate objects, lights and parallax that pull the eye off them or make the pose look unstable.
- Use foreground/mid/background for depth, but do not let decorative parallax obscure the subject. Lower edge contrast and soften edges with depth and haze so the planes separate, keep justified focal or landmark exceptions crisp, and compare all depth layers again after the grade.
- Check camera and object motion together.

## Plan collisions/contacts

- Mark surfaces, bounds and paths needed for animation/simulation.
- Leave clearance for deformation/secondary motion.
- Use real contact geometry where shadows/physics depend on it. Play the shot and find boundaries that touch or line up by accident: make each an intended contact or a clear overlap in depth, changing pose, camera, separation or contour where it is unclear which object owns the edge.

## Review in 3D and projection

- Plan/side/perspective debug views plus final camera.
- Check midpoint/high-overlap states.
- Update blocking when lens/aspect changes materially.

## Failure modes to catch

- Detailed asset creation before spatial relation works.
- Good plan view but unreadable final projection.
- No clearance for later cloth/secondary motion.
- Camera changes after blocking without restaging.

## Completion checks

- [ ] Proxy blocking establishes scale/relations.
- [ ] Key projected silhouettes/occlusions reviewed.
- [ ] Interaction/contact geometry is usable downstream.

## Preserve spatial continuity across cameras and physical outputs

For still-derived 2.5D motion, separate foreground, subject and background into the shallowest geometry that can support the required parallax. Project or map the photographic information onto that geometry, keep the source camera relation explicit, and limit the camera move to the range where missing sides, stretched projection or false depth do not become visible.

Across cuts or alternate cameras, establish the action axis, eyeline and screen direction from the actual 3D geography. Preserve them while they support orientation; when crossing the axis deliberately, use a neutral/re-establishing view or enough spatial evidence for the viewer to rebuild the relationship.

For projection, immersive or multiscreen work, model the measured output surfaces, projector/display poses, viewing zones, occluders and relevant ambient light as part of the scene. Keep authored content coordinates separate from the calibrated warp/blend transform. Test scale, hierarchy, seam behaviour and motion from representative site viewpoints rather than judging only an unwarped desktop preview.

## Block navigable and physically captured 3D systems from their constraints

For a navigable environment, establish landmarks, circulation, camera/user zones, scale references and density changes before detailed scenery. Leave the clearances needed by moving subjects, cameras and interactive paths, and test whether focal hierarchy survives from more than one allowed viewpoint.

When physical models, replaceable components or stop-motion elements are part of the 3D workflow, design seams, access and registration around the required posed form and capture camera. Keep scale, lens/focus/exposure references and stable registration marks sufficient to distinguish intentional object movement from camera/stage drift.

For a physical cyclic display, zoetrope-like system or phased installation, model phase positions, viewing geometry, occlusion and cycle rate together. Prototype the observer/viewing mechanism at small scale before multiplying objects or increasing speed; the 3D arrangement and temporal phase must jointly produce the intended moving illusion.
