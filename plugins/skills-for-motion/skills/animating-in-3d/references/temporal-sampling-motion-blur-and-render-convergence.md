# Temporal Sampling Motion Blur and Render Convergence

> **Load when:** shutter/exposure, temporal samples, sub-frame deformation, motion blur, denoising stability or sequence-level render convergence.
## Model shutter interval and samples

- A rendered frame integrates scene appearance over an exposure interval. Define shutter open/close (or angle), sample distribution and transform/deformation evaluation through time.
- Motion blur from camera, rigid transform, deformation and particles may need different data/sampling support.
- Do not confuse more spatial samples with better temporal sampling.

## Control alias and readability

- Too few temporal samples strobe/noise; too much blur can destroy text/brand edges and contact timing.
- Use velocity/deformation motion vectors only when they correctly represent the motion.
- Graphic work may deliberately shorten shutter.

## Test convergence

- Compare temporal sample counts/shutter settings on fastest/high-contrast movement.
- Measure image difference/noise but inspect perceptual motion.
- For stochastic rendering, separate light-sampling convergence from temporal integration.

## Coordinate post/encode

- Frame interpolation/retime after rendering changes motion cadence and may not recreate correct 3D blur.
- Check final encode/chroma/compression on blurred edges.
- Keep timebase/frame timestamps exact.

## Temporal integration

A physically motivated rendered pixel approximates an exposure integral \(I=\frac{1}{\Delta t}\int_{t_o}^{t_c} R(t)\,dt\). Temporal samples approximate this integral; their number/distribution should resolve the fastest projected change. Uniform, stratified or shutter-weighted samples have different noise/alias characteristics.

Keep shutter duration independent from presentation frame duration conceptually. A 180-degree shutter is one stylistic convention, not a universal optimum. Text, line art and UI may require much shorter effective shutter, while realistic camera movement may tolerate more blur.

## Failure modes to catch

- Spatial supersampling used to fix motion strobe.
- Incorrect motion vectors on deforming geometry.
- Cinematic shutter smearing essential type/logo.
- Interpolation used as substitute for correct shuttered render without review.

## Completion checks

- [ ] Shutter/time-sample model explicit.
- [ ] Fastest motion has convergence/readability test.
- [ ] Final frame/timebase/encode inspected.

## Generate sample times from the shutter model

Represent the frame time and shutter interval explicitly. If presentation frame `f` occurs at time `t_f`, define shutter open and close relative to that frame, then place temporal samples inside `[t_open, t_close]` using the renderer's actual distribution. `scripts/render_sampling_budget.py plan.json` (`fps`, `shutter_angle_deg`, `temporal_samples`, `screen_velocity_px_per_s`, optional `shutter_center_offset_frames` and `max_motion_per_sample_px`) gives the exposure, blur extent in pixels and motion per sample bin, and warns when a bin moves further than the threshold; it assumes uniform bins, so compare with the renderer's own distribution.

Uniform midpoint samples, stratified samples and shutter-weighted samples are different estimators. Do not infer the renderer's temporal pattern from sample count alone. Preserve shutter phase as well as shutter duration when contact timing or fast motion makes the exposure centre important.

At every temporal sample evaluate the state that actually changes: camera, rigid transforms, deformation, particles, lights and any procedural or simulated system contributing to the pixel. Reusing integer-frame geometry with a subframe camera does not constitute full motion sampling.

When topology changes inside the shutter interval, decide how the renderer represents birth/death or changing surfaces. Do not interpolate vertex arrays across unrelated topology solely to manufacture intermediate states.

## Diagnose sequence instability by cause

When a rendered sequence flickers or swims, separate at least four candidate causes:

- spatial Monte Carlo variance at a fixed scene time;
- insufficient temporal samples or incorrect motion state;
- changing adaptive-sampling budgets or seed behaviour;
- temporal denoiser/history failure at disocclusions or fast edges.

Probe one dimension at a time. Render a fixed-time repeated-sampling test for spatial variance, then a deterministic moving-state test for temporal sampling. Compare denoiser on/off or history reset only after identifying whether the underlying render is stable.

Do not increase every sample budget at once. Allocate work to the mechanism that actually produces the visible instability, then recheck the sequence rather than one clean still.
