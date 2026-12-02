# Spatiotemporal Consistency and Correction

Use this reference when a generated sequence must preserve identity, geometry, count, text, camera or spatial structure through time or across viewpoints.

## Decompose consistency by component

Do not ask whether the video is simply "consistent". Track the components that matter:
- subject/character identity;
- object geometry and topology;
- object count and persistent identity;
- text, numbers and symbols;
- material and colour markers;
- world layout and background structures;
- camera/projection;
- motion path and causal state;
- visibility/occlusion;
- generated effects whose stochastic variation is allowed.

For each component state what is invariant, what may change, and the event that permits the change.
## Multi-view learned volume stylisation

When a learned style is applied to smoke, cloud, magic or another 3D volume, a successful hero view is insufficient. Constrain the treatment across several representative viewpoints and reuse the resulting stylised volume or view-consistent volumetric representation in the scene.

Test:
- front/side/oblique or shot-relevant cameras;
- internal structure and silhouette at changing depth;
- temporal evolution of the underlying simulation;
- whether style details remain attached to volume structure rather than to one image plane;
- lighting/compositing behaviour required by the final shot.

If the method produces independent styled images rather than a reusable spatial volume, describe it that way. Do not claim multi-view geometry or volumetric consistency from one rendered camera. Choose the route from the camera and from reuse. When the shot keeps one fixed or barely moving camera and the volume is not reused, stylising the rendered frames per view and checking them across every frame the camera will see is enough and cheaper. When the camera travels, or the volume is relit, composited into other shots or reused, stylise the volume from the representative views together, not one view and then the rest. When the learned style will not hold across those views, build the look into the volume's own shader and simulation controls and keep the learned result as a reference.
## Choose scene representation from the requested edit

A generated/reconstructed scene can be plausible while unsuitable for the next operation.

- A **radiance field** primarily represents view-dependent appearance for novel-view synthesis; do not infer an editable mesh or stable material from it.
- **Anisotropic Gaussian primitives** can render novel views efficiently, but primitive identity is not automatically semantic object identity or surface topology.
- An **implicit/SDF surface** can support continuous shape queries or extraction, but extraction resolution/isovalue changes geometry.
- A **canonical plus deformation model** can represent dynamic scenes, but persistent motion groups/tracks must survive before local retiming or intervention is trustworthy.

Calibrate camera and scale, separate camera motion from scene motion, inspect held-out viewpoints, and introduce explicit proxies when collision, relighting, interchange or precise editing exceeds the learned representation.

When fitting scene or motion parameters from images/trajectories, decompose the objective into interpretable terms, fix known quantities, normalise unlike losses, bound ambiguous parameters and test held-out frames/views. A lower total loss is not sufficient if the fit trades away identity, camera truth or a required motion accent. To test whether the fitted parameters are identifiable, refit from several different starting values and from a held-out event: parameters that move together, or land in different places at a similar loss, are not pinned down by the data, so fix one from a known value or bound it harder. For continuous learned deformation, preserve the state representation needed to sample requested times and distinguish retiming the same trajectory from changing the underlying dynamics.

## Attach marks, gaze, reference performance and agency to the right owner

Assign generated/stylised edges or marks to geometry, shader/material, light, effect or compositing according to what they should follow. A camera-facing texture that belongs to a moving/deforming subject needs stable surface or tracked anchors at enough spatial scales to avoid sliding and ghosting through starts/stops.

For performed gaze, decide whether the subject addresses the viewer or an in-world target and constrain the eye line/camera accordingly. Changing focal length, camera distance and orthographic scale are different operations even when the framed subject size looks similar. When a generated plate must match or sit beside a camera from another tool, record whether it is perspective (with its focal length and the sensor or filmback width, or its field of view) or orthographic (with its scale), plus the camera-to-subject distance and the output framing, and use orthographic only when the shot should read flat with parallel lines kept parallel. To change how large the subject frames, move the camera for a different perspective and parallax, change the focal length for a different field of view from the same spot, and change orthographic scale for size with no perspective change; compare a frame at each end of the move for edges that disagree.

When live-action/reference performance guides generation, retain mechanically observed contacts, load/support sequence, breath and timing before choosing stylisation. For rotoscope or image-level cleanup, decide which source facts survive, key topology/occlusion changes explicitly and preserve a reversible mapping to the unpainted source where the workflow requires it.

For generated character/object agency, distinguish purposeful changes in speed, direction or response from passive drift/noise. To make an object read as self-directed, put the change of speed or direction at the event that provokes it, in the prompt and as a high `motion_change` score for that frame in the input to `scripts/keyframe_anchor_planner.py`, so the planner keeps it as an anchor, then compare the clip with a passive version of the same path: if the two read alike, strengthen the anchor at the event, and if the object seems to scheme beyond what the performance, symbol or brand needs, reduce the change. Supporting actions such as breath, glance, blink, fidget, weight shift or environmental reaction should attach to the dramatic/event beat and intended attention, not run as independent perpetual loops. Express internal state through observable posture, gaze, contact, gesture or environmental response and review whether that change reads at the actual shot distance and duration. When a form promises one kind of behaviour (heavy, rubbery, mechanical, weightless) and the generated motion delivers another, hold the appearance references and seed fixed, regenerate the motion at several levels of realism or exaggeration, and keep the level whose motion matches what the form promises; more realism is not automatically better, and if no level matches, change the form or the motion description, one at a time.

## Use correspondence as a diagnostic, not identity proof

Feature registration or optical flow can reveal displacement, slipping and inconsistent motion between frames. Check occlusion, low-texture regions and model residuals before using those correspondences to propagate masks or generated edits.

A dense apparent-motion field is not physical 3D velocity and a low registration residual in the wrong region does not prove the designed insertion is stable. Inspect witness regions where the audience actually sees the relationship.

For painterly or screen-facing marks, anchor generated texture to stable object/deformation relationships rather than independently resampling each frame. Author line boil or instability with deliberate amplitude/cadence; accidental per-frame noise is not equivalent to hand-redrawn variation. For work that imitates animation on a persistent surface (chalk, sand, charcoal, wipe and redraw), fix the framing and the surface texture, treat each frame as the previous state plus marks added, moved or erased, and generate each frame from the one before so the surface stays one surface. Decide which retained traces (smudges, ghosts of erased marks) belong to the image and keep them on purpose; plan what can be erased, because regeneration cannot bring back a rubbed-out mark, and anchor any state that must return. Play the result at speed: a surface that shimmers or marks that crawl mean the texture was resampled per frame, so anchor it to the surface.

## Correct the owning component

When the first divergence is found, correct the representation that owns it:
- identity/reference drift: strengthen or re-anchor identity-specific conditioning;
- geometry/count: use mask/depth/explicit proxy or narrower regeneration;
- camera: correct the camera track or viewpoint constraint;
- text/symbol: replace with deterministic type/vector construction when exactness is required;
- foreground edge: use matte/despill/edge-RGB repair instead of another full-frame generation;
- character motion: preserve contacts, gaze, phrase timing and hand off detailed cleanup/retargeting when needed.

Stop when the components required by the task remain coherent across representative time/view conditions and any unsupported representation capability is explicitly handed off.