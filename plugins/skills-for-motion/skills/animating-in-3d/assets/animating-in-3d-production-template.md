# Animating in 3D Workbench

Use this as a working scene/shot sheet when several 3D decisions must stay compatible. Omit sections that do not affect the job.

## Scene purpose and decisive states

- Scene / shot:
- What changes through time:
- What the viewer must read:
- First important state:
- Hardest or most failure-prone state:
- End / handoff state:
- Intentional stylisation or physical departures:

## Coordinate and time basis

- World unit and scale reference:
- Up axis / handedness:
- Transform convention:
- Frame rate / time-code convention:
- Start / end semantics:
- Required subframe sampling:
- External coordinate conversions:

## Camera and spatial blocking

- Projection type:
- Filmback / focal length / orthographic scale:
- Near / far clip:
- Camera path / orientation rule:
- Protected screen regions / crops:

- Key subject bounds / depth layers:
- Important contacts / occlusions:
- Plan / side / debug views required:

## Geometry and topology

- Representation: mesh / curve / points / instances / volume / implicit / hybrid
- Topology policy: fixed / may change / declared change events
- Stable IDs / correspondence required:
- Structural planes / articulation landmarks:
- Silhouette-critical geometry:
- Attribute domains and transfer rules:
- Deformation stress cases:
- Deliberately open / non-manifold structure, if any:
- Shot-specific corrections and their camera/time limits:

## Paths, pivots and hierarchy

- Mechanical / optical pivots:
- Parent / constraint ownership:
- Path geometry:
- Traversal / arc-length rule:
- Orientation frame / bank / roll rule:
- Closed-loop seam requirement:
- Space-switch / reparent continuity requirement:

## Instances and procedural population

- Prototype(s):
- Distribution and seed:
- Stable instance ID policy:
- Per-instance attributes:
- Effector / field order and falloff:
- Realisation triggers:
- Population / LOD / culling limits:

## Deformation and rig state

- Deformer / rig stack order:
- Control spaces:
- Volume / length / attachment invariants:
- Correctives:
- Skin influence receiver limits:
- Stress poses:
- Bake representation if live controls cannot transfer:

## Material, light and render behaviour

- Material family / dominant optical response:
- Coordinate attachment for texture / marks / groom:
- Diagnostic light setups:
- Highlight / reflection / shadow rules:
- Detail frequency bands that survive delivery:
- Render engine / colour pipeline assumptions:
- Shutter / temporal samples:
- Spatial samples / denoiser / seed policy:
- Required passes / AOVs and their spaces:

## Simulation and cache interface

- Simulation representation:
- Collision / render representation:
- Physical scale / solver timebase:
- Persistent identities / birth-death / topology events:
- Cache invalidators:
- Restart / checkpoint state:
- Retime policy:
- Velocity / motion-blur treatment after retime:
- Hard event constraints versus softer shape preferences:

## Reconstructed / inverse 3D

- Observation / capture source:
- Camera calibration / metric scale confidence:
- Representation: mesh / radiance field / Gaussian / implicit / dynamic hybrid
- Required edit: view / geometry / relight / collision / retime / interchange
- Unobserved or unreliable regions:
- Explicit proxy / fallback geometry:
- Parameters allowed to change:
- Objective terms / bounds / regularisation:
- Held-out view / time checks:

## Plate and compositing interface

- Plate orientation / distortion model:
- Tracking / solve space:
- Undistort / redistort order:
- Alpha convention:
- Depth / normal / position / vector units and spaces:
- Matte / despill / transparent-edge requirements:
- Projected stroke / contour attachment, if used:

## Interchange and delivery

- Receiver and required retained semantics:
- Chosen format / cache representation:
- Unsupported live features that must be baked:
- Bake sample rate / interpolation:
- Coordinate conversion boundary:
- Stable names / IDs:
- Texture / cache path assumptions:
- Fresh-import frames to compare:
- Final canvas / frame sequence / encode assumptions:

## Failure probes

Record only probes that can change the scene:

- non-hero view / rotation / deformation stress:
- fastest path / orientation degeneracy:
- near/far clip crossing:
- dense instance / LOD transition:
- topology / attribute-transfer edge case:
- deformation / contact stress:
- simulation restart / retime boundary:
- held-out reconstructed view / time:
- fastest blurred / denoised motion:
- plate edge / matte / distortion round trip:
- clean downstream import:

## Continue from this state

List only the editable scene, caches, required external dependencies and unresolved 3D limits another practitioner needs to continue the work. Do not add approval, evidence or provenance fields that no 3D operation consumes.
