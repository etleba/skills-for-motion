# Dynamic 4d Scenes and Deformation Models

> **Load when:** dynamic reconstruction, 4D Gaussian/point scenes, persistent tracks, continuous deformation fields, captured scene motion or conversion from learned scene state into editable motion controls.
## Represent persistent identity through time

- Dynamic scenes need canonical object/world identity plus time-varying pose/deformation/appearance rather than independent per-frame reconstructions.
- Separate rigid camera motion, rigid object motion, nonrigid deformation and appearance/lighting change where controllability matters.
- Use stable tracks/IDs across occlusion when possible.

## Choose temporal representation

- Canonical-space deformation fields, dynamic Gaussian/point primitives, skeleton/mesh deformation, scene flow, or learned latent dynamics have different editability and topology assumptions. Choose by the edit the shot needs: skeleton or mesh deformation when the result must be posed, keyed or retargeted; a canonical-space field or dynamic primitives when captured appearance must replay with limited edits; scene flow when only per-point motion is needed.
- Continuous-time functions help interpolation but do not guarantee physical validity.
- Anchor key times/poses when long-horizon drift is possible.

## Control/edit the scene

- Expose object trajectory, deformation, camera and time independently where the representation permits.
- Use point/feature tracks or 3D constraints to correct learned motion.
- Keep deterministic overlays/geometry for exact elements.

## Validate temporal geometry

- Inspect novel time/view combinations, occlusion/reappearance, identity, deformation smoothness and camera disentanglement.
- Track point trajectories/landmarks and compare to rendered evidence.
- Do not call view-synthesis quality proof of editable 4D correctness.

## Dynamic-scene factorisation

A useful machine-editable factorisation is

\[
x_t = D(x_c,t;\phi), \qquad I_t = R(\mathcal S_c, D, C_t, L_t),
\]

where \(x_c\) is canonical-space geometry/primitive state, \(D\) maps canonical points into time \(t\), \(C_t\) is camera state and \(L_t\) covers appearance/lighting terms. This separates camera change from object deformation and makes trajectory editing possible without regenerating every frame independently.

For dynamic Gaussian/point representations, retain primitive identity and deformation continuity; pruning/splitting that changes IDs can break tracks. For topology-changing events, use explicit event boundaries or representations that permit birth/death rather than pretending a single smooth deformation field is sufficient.

## Failure modes to catch

- Dynamic object deformation absorbed into camera motion.
- Per-frame reconstructions with no persistent identity.
- Long interpolation drifts away from anchor geometry.
- Appearance score used as geometry/physics proof.

## Completion checks

- [ ] Camera/object/deformation components are distinguishable.
- [ ] Persistent IDs/anchors survive occlusion/time.
- [ ] Novel time/view/control edits are tested.

## Separate camera motion before trusting scene tracks

When dynamic reconstruction begins from video, solve or otherwise account for camera motion before interpreting changing image position as object deformation. Compare world-space and camera-relative tracks. A smooth screen-space path can still be wrong if the learned deformation absorbed a camera error.

Maintain persistent semantic IDs or motion groups for the entities the edit must control. Detect gaps, births/deaths and sudden reassignments separately from geometric jumps. If a track swaps to another plausible nearby feature, ordinary speed/acceleration diagnostics may remain smooth; confirm identity through appearance, neighbourhood, object membership or an explicit anchor.

Fit editable controls only after deciding which correspondence is trustworthy. A control cage, rigid group, skeleton or sparse trajectory can be a better edit representation than thousands of uncertain primitive tracks.

## Sample continuous deformation at real times

For a continuous deformation model, evaluate state at requested physical or scene times rather than assuming evenly spaced frame indices. Derive velocity from the same time parameterisation used for rendering, retiming or motion blur.

Changing `t_output -> t_source` retimes an existing motion. Changing force, material or control parameters and integrating a new trajectory is a resimulation. Keep those operations distinct: time warping may preserve the original path while changing speed, but it does not produce the physical trajectory that new forces would have generated.

When temporal regularisation is used, preserve authored impacts, holds and high-frequency accents as explicit protected events. Validate between integer presentation frames if the renderer or downstream operation samples subframes.

## Mark extrapolation as inference

Observed-time coverage and unseen-time prediction are different evidence. When an edit asks for motion outside captured time, identify the interval as extrapolated and constrain it from an explicit dynamics/control model or new observations where possible.

Do not present a plausible generated continuation as recovered source motion. For production, either validate the extrapolated interval against the intended behaviour or replace it with an authored controllable segment.

## Local continuous-state and track operations

Use `scripts/dynamic_scene_track_audit.py` with explicit per-track active ranges so deliberately short-lived objects are not mislabelled as dropout. The tool measures velocity at segment midpoints and acceleration between those midpoint velocities, which keeps uneven sample spacing mathematically consistent. An optional camera track produces camera-relative path diagnostics without claiming semantic disentanglement.

Use `scripts/deformation_state_integrator.py` when a continuous deformation/control state can genuinely be represented by the supplied linear ODE. It integrates that state at requested times with RK4. More complex neural fields, nonlinear mechanics and contact require their own model/backend.

Keep **retiming** and **resimulation** distinct. Querying the same continuous state at a different time parameterisation reuses its existing dynamics; changing forces, contacts, material or control law requires solving a changed state evolution. Do not call one the other merely because both produce new frame times.

## Fit explicit motion handles from trustworthy tracks

When several persistent points belong to one rigid object or motion group, choose a reference frame and fit one rigid transform to their 3D correspondences at each target time. Inspect per-point and RMS residuals. A low residual supports using the fitted transform as an editable object handle; a high residual means the group is non-rigid, mistracked or incorrectly grouped.

Require at least three non-collinear correspondences for a fully constrained 3D rigid orientation. Do not infer a unique rotation from points lying on one line. When the residual structure is localised, split the tracks into coherent rigid groups; when deformation is genuine, move to a skeleton, cage, deformation field or other non-rigid control representation.

Use `scripts/rigid_track_fit.py` for this rigid-group branch. It returns per-frame 4x4 transforms and residuals from declared persistent tracks; it does not convert a deforming subject into a rigid object merely to obtain a transform.
