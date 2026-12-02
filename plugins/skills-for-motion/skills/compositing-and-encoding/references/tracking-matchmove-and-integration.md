# Tracking, Matchmove and Integration

> **Load when:** attaching a layer to something that moves in a plate (a screen, a sign, a wall, a page); stabilising a shot; estimating motion between frames (flow) for alignment, masks or temporal work; judging whether a track can be trusted; making an added element share a plate's camera, lens, blur, grain and light; using reconstructed or generated scenes as inputs; measuring drift in captured or generated sequences.

## Contents

- Track a plane
- Read the track before using it
- Use the track
- Stabilise
- Dense flow
- Integrate the element with the plate
- Reconstructed and generated scenes as inputs
- Drift in captured and generated sequences
- Failure signatures and corrections
- Completion checks

## Track a plane

`registration_flow.py track --frames plates/ --region 84,54,152,92 --out track.json --model homography --reference-index 0 --overlay-dir overlay/ [--holdout-dir mattes/] [--pattern "*.png"]`

- The region (x, y, w, h in the reference frame) must be a flat, well-textured area that stays in view: a poster, a screen bezel, a wall with detail. Not a face, a cloud, a repeating pattern or anything that moves on its own. Mark the part that is clearly plane, not the whole object.
- The reference frame (`--reference-index`) is the plate where the plane is largest, sharpest and least occluded; every frame is matched against it. The tracker warps the reference by the previous frame's estimate before matching, so errors do not accumulate frame to frame.
- Choose the model from the geometry: `translation` for a flat sign seen face on moving only, `similarity` adds rotation and scale, `affine` adds shear, `homography` is a plane in perspective. The simplest model that explains the motion is the most stable; if a homography wobbles, try the simpler one.
- The track file (`assets/tracking-and-matte-handoff.schema.json`) holds, for each frame, a matrix from reference to that frame, a status (`reference`, `tracked`, `weak`, `lost`, `interpolated`, `manual`), a score, a residual and, if `--holdout-dir` was given, the matte of foreground that must stay in front of whatever is pinned.
- `--overlay-dir` writes each frame with the tracked region outlined. Play it. A low residual is not a good track: a quad that slides off the texture while the residual stays small is common.

## Read the track before using it

1. `registration_flow.py residuals --track track.json --max-residual 0.5` summarises residuals, scores, statuses and sudden jumps in the tracked corners. Weak and lost frames are listed by number.
2. Look at the overlay on every weak and lost frame: occlusion by a hand or a head, motion blur, a light change or the plane leaving the frame. Fix by hand where you can (set the matrix and mark `manual`), or key a short span rather than trusting an interpolation.
3. A sudden jump in a corner between two frames is a failure of the tracker or a cut in the plate; neither should be smoothed over.
4. For an authored list of measured errors (for example from a survey), `residuals --input residuals.json --max-residual 0.5` gives the mean, median, maximum and the indices above the limit.

## Use the track

- Pin a layer: `geometry_transform.py pin --layer logo.png --corners "100,70;180,70;180,110;100,110" --track track.json --plates plates/ --out-dir pinned/ [--holdout-dir mattes/]`. The corners are in the reference frame (clockwise from top-left); each frame moves them through that frame's matrix and warps the layer in associated linear light. The result is the layer over each plate; `--layer-only` writes the layer alone, ready for a stack. A holdout matte keeps the foreground (a hand over the screen) in front.
- Validate by eye at speed: the pinned element should be locked to the plane's texture, not to its outline. Check it again after any change to the matte or the grade.
- Take a track that is good over part of a shot and key the rest by hand; a pinned element that leaves its plane for three frames is worse than one that is knowingly keyed.

## Stabilise

`registration_flow.py stabilise --frames plates/ --track track.json --out-dir steady/ --mode lock|smooth --window 9`

- `lock` warps every frame so the tracked plane stays where it was in the reference; use it to work on a plane, then reverse.
- `smooth` removes only the jitter, the track minus its moving average over `--window` frames, and keeps the intended camera move.
- The report gives the largest correction and the border it uncovers; crop or scale to hide the border, or fill it, and check the result for warp artefacts at the edges and for a stabilised move that now looks mechanical.

## Dense flow

`registration_flow.py flow --a f1.png --b f2.png --out flow.npy --colour flow.png --mask bad.png --warped f2_in_f1.png --levels 4 --window 7 --iterations 5`

- Flow estimates a motion vector for every pixel from A to B. It also computes the backward flow to build a forward-backward consistency mask: pixels where the two do not agree are occlusions and disocclusions and are marked as unreliable. A texture confidence map marks flat areas where no flow can be measured.
- Check before using it for alignment, masks or temporal processing: look at the colour picture (a smooth field, not a mosaic), at the unreliable mask (it should hug moving boundaries and flat areas), and at the warped B (it should resemble A everywhere except the masked parts).
- Increase `--levels` for large motion; reduce it and the window for fine motion. Flow fails on repeating texture, transparency, large rotation and blur; do not trust it there.
- To propagate a matte or a drawing along the flow, treat it as assistance: key topology and ownership changes by hand, repair chatter without sterilising the authored line or texture, composite over the target background and keep the flow and matrix files so the result can be traced back to the untouched source.

## Integrate the element with the plate

A tracked element still looks pasted on until it shares what the plate has:

- **Camera and lens.** A plate's projection and movement come from its lens and camera: remove the plate's lens distortion before compositing and put it back afterwards (the geometry reference), and match perspective against orthographic by the depth reading you want. Relate filmback, field of view, framing and subject distance; distinguish a camera move (parallax between depths changes) from a focal length change (everything scales about the centre).
- **Motion blur.** Give the element the plate's shutter (`composite_effects_builder.py motion-blur --path` with the plate's angle, see the loops reference).
- **Edges and softness.** Match the plate's edge sharpness; extend edge colour before any blur (matte reference).
- **Grain, black level and colour.** Add the plate's grain over the element, match black and white levels and colour (colour reference).
- **Light.** Add wrap, shadows and interaction (the effects reference).
- **Still-derived shots.** To animate a photograph, project elements onto shallow geometry (separate cards at depths, each warped by `pin` or `warp`) and combine a constrained camera move with footage timing, so the still gains parallax without becoming overactive.
- **Coupled boundaries.** Prototype the real camera, parallax, light and the physical-virtual boundary together with representative spatial tests, rather than judging the virtual environment on its own.

## Reconstructed and generated scenes as inputs

Scene reconstructions (radiance fields, Gaussian splats, implicit surfaces, meshes, a base scene plus motion) and generated shots reach the compositor as images, cameras and passes. The compositor's job is to verify them against the plate in image space, whatever method produced them:

- Pick the representation from the edit that is needed: view synthesis, geometry editing, relighting, collision, occlusion or interchange. A radiance field or splat serves view synthesis inside the region it was captured from; it is not editable geometry, so replace uncertain learned structure with an explicit proxy or a 2.5D construction when the edit needs one. An implicit surface (a signed-distance field) suits continuous shape operations and clean holdouts; when the next step needs geometry, ask for a mesh extracted at the zero level at a resolution finer than the smallest feature the holdout must follow, and check its silhouette against the plate.
- Test on views and frames not used to build it (held out), by `quality_metrics.py psnr`, `ssim` and `diff` against the real plate, and by plate versus render flow consistency; do not judge only a total loss.
- Calibrate camera and scale, and separate scene motion from camera motion; look for dropouts, identity swaps and camera-object entanglement in base-scene-plus-motion reconstructions before attaching handles or a control cage.
- When a pipeline passes data between tools, choose the interchange from what the receiver must keep, bake unsupported constraints or procedures at enough temporal samples while keeping the editable source, then reimport and compare transforms, deformation, camera and timing.
- A mesh with duplicate or degenerate faces, open or non-manifold edges, flipped winding or fold-overs breaks downstream passes; repair only defects that break the intended surface or the next operation.
- A fitted parameter set (a trajectory, a light, a camera) is checked on held-out frames and by what the parameters did, with known quantities fixed and the loss terms normalised, not only by the final loss.

## Drift in captured and generated sequences

- **Stable registration points.** In a physically captured frame-by-frame shot, track marks that are declared stable (registration pegs, a fixed background feature) with `track`, and judge their residuals separately from the intended movement of the subject. Intentional boil has a cadence and coherence; accidental drift is slow, one-directional or camera-shaped.
- **Long generated sequences.** Separate the static support (what must stay put), the intended dynamic regions, the camera move and the time windows over which control applies. Inspect early, middle and late checkpoints, measure drift only against regions and anchors meant to stay stable (`track` on those regions, then `residuals`), and recover by re-anchoring keyframes or identities, constraining trajectory, depth or camera, compositing a stable support, or generating shorter segments. Keep the intended flow separate from the consistency measure: report motion energy (for example `quality_metrics.py diff` between spaced frames) beside drift, so a frozen sequence does not score as consistent.
- **Replaceable parts.** If a physical build uses swappable components, plan seams and access around the animated form and test assembly, handling and visibility under the capture light; change the split or concealment where a replacement breaks continuity.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| pinned element slides over the plane | track locked to an outline, or drift | track texture, shorter reference, key by hand |
| element jitters | noisy track | simpler model, smooth the track, longer window |
| layer pops at one frame | lost or weak frame, or cut | inspect overlay, key by hand |
| foreground passes through the pinned element | no holdout | holdout matte on the track |
| stabilised shot looks stiff | lock where smooth was meant | `--mode smooth` |
| flow field mosaics | weak texture or repetition | use the unreliable mask, a feature track |
| element looks pasted on | missing plate lens, blur, grain or light | integrate each |

## Completion checks

- [ ] The tracked region is a flat, textured, stable area, and the model is the simplest that fits.
- [ ] Every weak or lost frame was looked at and handled.
- [ ] The overlay was played at speed and the element holds to the texture.
- [ ] Foreground that crosses the element has a holdout matte.
- [ ] The element shares the plate's lens, blur, grain, black level and light.
- [ ] Reconstructions and generated sequences were checked on held-out frames and against stable anchors.
