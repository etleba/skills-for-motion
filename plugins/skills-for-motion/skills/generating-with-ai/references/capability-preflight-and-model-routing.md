# Capability Preflight and Model Routing

Use this reference when deciding whether a generative model is the right production mechanism, which representation is required, or when a model-dependent operation may need a deterministic fallback.

## Start from the required control

Describe the result in terms of what must remain controllable after generation:
- subject or identity;
- geometry, object count and spatial relationships;
- action, contact and causal events;
- camera and viewing region;
- exact text, symbols or data;
- material, light, colour and style;
- start, end and intermediate temporal states;
- editability, relighting, collision, retiming or interchange;
- delivery resolution, alpha, duration and host behaviour.

Choose the production route from those requirements, not from model novelty. When a shot combines routes (for example a generated plate, deterministic type and a 3D element), first state in one sentence what the shot shows, how it moves and how each part is built. Reject a combination whose parts disagree on the central metaphor, scale, light direction, type treatment or motion mechanism, and fix it by changing the route of the part that disagrees, not by averaging the two. Build one test frame, or a short clip if the combination moves, before committing to the full range.
## Route by representation

- **Text-to-image/video:** use when visual invention is broad and the required constraints can be expressed or checked after generation.
- **Image-to-image/video:** use when an existing appearance, composition or subject must anchor the result.
- **Video-to-video/editing:** prefer when source motion or structure is already useful and appearance needs changing without rebuilding the performance.
- **Keyframe/trajectory/pose/depth/mask conditioning:** use when important temporal or spatial states must remain explicit.
- **Prompted segmentation:** use to propose an editable region, then inspect and refine the mask before changing the image.
- **Learned restoration or super-resolution:** use only when plausible reconstructed detail is acceptable under the task's fidelity constraints.
- **Deterministic image processing:** prefer for exact text, measurements, known geometry, ordinary resampling, colour/alpha correction or a defect with a well-defined reversible transform.
- **Explicit 2D/2.5D/3D:** prefer when the work requires dependable geometry, collision, relighting, camera freedom or downstream interchange.

A plausible novel frame is not automatically a better representation. If a deterministic or explicit scene construction satisfies the hard constraints with less uncertainty, use it.
## Treat model capability as empirical

Do not infer a control from a product category or prompt syntax. For the actual backend determine whether it supports the needed image references, masks, negative constraints, seeds, keyframes, trajectories, duration, aspect ratio, frame rate, output alpha or edit mode.

When a required package or model is not installed, say so and use an available route. Do not silently install a heavyweight ML stack or emulate a learned metric with an unrelated calculation.

For local scripts in this Skill, optional dependencies are capability branches. A dependency-free self-test can validate input handling and failure behaviour, but it cannot prove the optional model itself works.

## Match reconstruction freedom to fidelity risk

Classify a requested change before choosing a learned reconstruction:
- **strict preservation:** exact text, logo geometry, product facts, measurements, personal identity or documentary evidence;
- **bounded interpretation:** cleanup or enlargement where some plausible detail may change but core structure must remain;
- **creative invention:** new texture, detail, motion or scene content is intentionally allowed.

Increase generative freedom only when the task allows it. A sharper invented face, letter or product edge is a failure under strict preservation even if it looks convincing.
## Preserve scene-layer and override semantics

When generated elements enter a layered 3D/scene system, keep stable object identities and distinguish local opinions, referenced assets, deferred payloads and variants. Resolve which layer/override wins and reconcile time samples/offsets before applying shot-specific changes. A flattened generated composite cannot substitute for these relationships when downstream overrides must remain editable.

## Spatial and dynamic scene routes

A reconstructed or learned scene must be judged against the intended edit. View synthesis, explicit surface editing, relighting, collision and interchange require different representations.

A radiance field or Gaussian scene can support novel views without supplying a reliable mesh, material model or persistent semantic object identity. An implicit/SDF representation can support continuous shape queries but may still need extraction before downstream tools can edit or collide with it. Dynamic learned scenes need persistent motion groups or tracks before local retiming or intervention is credible.

Use an explicit proxy, control cage, tracked plate, 2.5D construction or conventional 3D scene when the learned representation cannot expose the required control.

## Interactive and live generation

When a model path depends on camera, microphone, location, remote service or other permissioned capability, request it only in the context of the action that needs it. Preserve denial, cancellation, retry and a non-model fallback where the task remains usable without that input.

For live or realtime output, separate generative latency from playback state. Make requesting/generating/ready/error/cancelled state perceivable where it affects use, preserve control/reversal and recovery, and do not let an asynchronous model completion fire stale cues after the authoritative interaction or show state has moved on. Check repeated use and error prevention in the concrete task rather than treating an animation as sufficient status feedback.

In show/playback control, the cue/state machine and chosen clock or timecode remain authoritative. Define what an AI result means if it arrives early, late, twice, after cancellation or after reconnect; make retrigger/idempotency policy explicit; preserve operator override/safe reset; and measure relevant generation-to-cue latency/jitter on the actual playback path before a live dependency is accepted.

Stop preflight when the chosen route exposes every hard constraint, any model-dependent uncertainty is explicit, optional dependencies are known, and a deterministic or explicit fallback exists for constraints the generator cannot reliably own.