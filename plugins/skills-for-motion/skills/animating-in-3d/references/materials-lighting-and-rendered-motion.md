# Materials Lighting and Rendered Motion

> **Load when:** combining animated materials, textures, lights, emissive behaviour, reflections, shadows and render sampling specifically for 3D motion

## Use a coherent shading model

- Track base colour, roughness/specular/IOR, metallic/dielectric behaviour, transmission, volume/subsurface, normals/displacement and emission in a consistent renderer/material convention.
- Material appearance depends on light/environment/camera/display; judge it under movement.
- Stylisation may violate energy/BRDF conventions deliberately, but the temporal rule should remain coherent.

## Light moving geometry

- Use stable world/object lighting relationships unless a screen-space graphic effect is intended. Separate the subject first by pose, background mass and value, then assign key, fill, rim and atmosphere by narrative priority; compare with the rim or finishing light switched off, and a subject that disappears depends on it.
- Check shadow/highlight continuity, reflections, light linking, and contact as geometry/camera moves. Reinforce intended contact with local occlusion or a contact shadow, remove those cues where the objects should read as separate, and check both at the frames of contact and release.
- Temporal lighting changes should have a motivated/story/graphic cause.

## Manage texture coordinates

- UV/object/world/triplanar/procedural coordinate choice determines whether texture sticks, stretches or swims during deformation.
- Use filtering/mips/aniso to control temporal alias.
- High-frequency bump/normal detail can sparkle under moving lights.

## Render diagnostics

- Use diffuse/specular/normal/depth/ID/clay passes to isolate material vs light vs geometry failures.
- Check motion blur/denoise because they change highlight/material perception.
- Proof with final display transform and target encode.

## Failure modes to catch

- Screen-space texture accidentally sliding across object.
- Animated highlights not responding to actual light/geometry.
- Normal detail shimmering under motion.
- Grade used to hide incorrect material/light relationship.

## Completion checks

- [ ] Material coordinate/light assumptions are explicit.
- [ ] Moving-light/camera/object test preserves material identity.
- [ ] Diagnostic passes can isolate appearance failures.

## Build material identity in layers

Diagnose appearance from the largest causal cue downwards. Start with bulk material and interface behaviour, then meso-scale construction, then microstructure and accumulated history. Do not use dense texture to hide the wrong base response.

A useful decomposition is:

- base geometry and thickness;
- dominant optical response such as diffuse, specular, metallic, dielectric, transmission, subsurface or emission;
- coating or clear layer;
- fibres, grain, weave or groom;
- construction seams and joins;
- wear, handling, exposure, flow or deposited material;
- shot-specific controls.

Disable fine detail and ask whether substance, scale and identity still read under representative motion. If not, repair the upstream response before restoring surface noise.

## Use diagnostic lighting deliberately

Compare a material under a simple broad light, a harder grazing light and the production environment. Neutralise colour when necessary to inspect highlight width, reflection clarity, roughness structure, normal response and layer separation without hue masking the problem.

Use the same diagnostic shape and the actual production geometry. A shader that reads correctly on a sphere can fail on the target because curvature, thickness, UVs, silhouette or scale changes the cue. Conversely, a target-only failure may be geometry or mapping rather than the material model itself.

Classify implausible parameter combinations separately from intentional stylisation. A stylised response may violate literal energy behaviour, but it should remain controllable and coherent as camera, light and object move.

## Control detail by spatial frequency and viewing condition

Separate broad form variation, intermediate construction and fine texture. Toggle each band while viewing the final distance, camera motion and delivery size. Fine detail that disappears at output size is cost without communication; fine detail that aliases or sparkles becomes an active motion defect.

Use scale-aware filtering, mip/aniso strategies and appropriate geometric representation for high-frequency cues. Where a detail must survive only at close range, transition it with a stable LOD rule rather than letting it pop or crawl.

## Make wear and imperfection causal

Derive variation from where the object is built, touched, rubbed, exposed, bent, heated, wetted, dragged or maintained. Let related channels respond differently: roughness may change before colour, a coating may wear without changing base geometry, and deposited matter may follow gravity or flow.

Random noise is appropriate only where the underlying process is itself usefully stochastic. Anchor procedural variation to object/world/deformation coordinates so the pattern remains attached through animation. For a real product, take the cues that make it specific (print, finish, characteristic wear) from captured surface data with its light removed, keep procedural controls for variation between shots, and test the combined material over each shot's camera and light range.

## Assign stylised cues to the representation that can own them

Place an outline, hatch, brush-shaped highlight, painted shadow or other stylised cue according to the relation it must preserve. Geometry-owned cues follow form; shader cues follow surface/light; camera-facing cues follow the view; comp cues can be appropriate when they intentionally depend on the final image.

For contours, decide whether colour, width and visibility respond to surface, light, depth, camera distance or focal role. For material boundaries, use thickness, bevel, seam, overlap, transmission and wear when the physical join matters instead of replacing the entire relation with a colour edge.

## Shape reflections, highlights and fibres as motion cues

Reflections should differ by substance and focal role. Compare clear, broad, interrupted and suppressed responses under shared lighting instead of making every surface equally glossy or equally distressed. A moving highlight can become more salient than the object motion; change response amplitude, breakup or temporal order when that hierarchy is wrong.

Design stylised highlight shape, colour, threshold and breakup in relation to the turning form. Preserve the relation as light or camera changes rather than painting a screen-fixed accent that drifts over the surface unintentionally.

Orient grain, weave, scratches, brush marks and fibres from manufacture, growth, flow and deformation. Groom needs clump hierarchy, gaps, transparency and light response as well as strand density. Inspect silhouette and internal movement together so added fibre detail does not erase the larger material read.

## Compare neighbouring materials and remove cues to diagnose identity

When two materials merge perceptually, compare value, hue/chroma, roughness, reflection shape, edge treatment and texture scale under the same light. Change the channel responsible for the conflict rather than arbitrarily increasing all differences.

Ablate cues one at a time. Remove colour, then fine texture, then coating or other secondary signals and ask whether the intended substance and scale remain identifiable on the actual geometry. Restore the smallest combination that supports the intended read.

## Build cheaper tiers without changing the material idea

For expensive materials, separate identity-defining cues from costly refinement. Bake, simplify, reduce frequency, cull invisible components or replace expensive geometry with an equivalent surface cue only when the important moving response survives.

Test the cheaper tier under the camera, lighting and motion that make the material hardest to preserve. Record only the representation assumptions the receiving renderer or scene needs, not a generic proof package.

## Keep captured colour state separate from scene-light state

When photographic capture supplies plates, textures, material references or environment lighting, determine whether the source is RAW/sensor data, rendered RGB, bracketed HDR radiance or already display-referred imagery before using its values inside the 3D scene.

Develop RAW inputs through the camera-specific black level, lens shading, demosaic/noise and white-balance stages needed to obtain a usable image representation. Do not treat undeveloped sensor values as ordinary albedo or environment colour.

For bracketed environment or reference capture, align moving content where necessary and combine exposures using their known exposure relationships while rejecting or down-weighting clipped samples. A merged HDR environment represents scene radiance only to the accuracy allowed by calibration, motion, lens and sensor response.

Keep display tone mapping downstream from scene-linear lighting/material calculations unless a deliberately display-referred look is the authored model. Adjust exposure, white balance and tone mapping as distinct controls; do not compensate for an incorrect light/material relationship by baking a display transform into textures or emitted light values. Choose the tone-mapping operator on the frames with the brightest lights: check highlight roll-off, local contrast, hue shifts in saturated lights and halos along high-contrast edges.
