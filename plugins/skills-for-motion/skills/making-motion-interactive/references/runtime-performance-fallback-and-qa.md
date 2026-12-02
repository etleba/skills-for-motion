# Runtime Performance, Fallback and QA

> **Load when:** setting a frame or latency budget; deciding what to degrade and in what order; spending animation cost where the eye is; building cheaper tiers of a look; delivering motion over limited networks or storage; defining fallbacks for missing capabilities; or validating on the real target. For finding why a particular animation misbehaves, load `runtime-diagnosis-and-capture.md`.

Runtime work has one question: does the intended motion survive the slowest device and the worst moment? Plan the budget, decide what gives way, check on the real thing.

## 1. Fix the budget first

The frame budget is `1000 / refresh rate`: 33.3 ms at 30 Hz, 16.7 ms at 60 Hz, 8.3 ms at 120 Hz. Take away the fixed cost of everything outside your script (style, layout, paint, compositing, the browser or engine) to get the budget your work really has. Plan for the slowest refresh rate and device that must work, not the development machine.

Measure the stage you are claiming about. Input handling, script, layout and style, draw submission, GPU completion, compositing, encode and decode, network and presentation are different costs, and a sum of authored durations is not a measured latency. Profile a representative workload after warm-up, state what each number covers, and judge by p95, p99 and the worst frame; an average hides the stall the viewer sees.

Simulate the scheduling before building it. `python scripts/frame_scheduler_sim.py workload.json` (the input is checked against `assets/frame-scheduler-workload.schema.json`) runs events against the budget. Give events a measured cost (`costs` per kind, with `cost_mode` p50, p95, max or `sequence` to replay a measured run), a `key` for coalescing, a `priority`, and `overhead_ms`. Choose the policy: `coalesce` drops an earlier pending event with the same key (pointer moves), `latest` does the same for keyed events only, `queue` keeps all. Use `"model": "vsync"` when an overrunning frame holds the next refreshes, to see dropped refreshes and latency from arrival to presentation. The report gives over-budget frames, queue depth and latency percentiles.

## 2. Decide what gives way, in order

Reduce cost before sacrificing meaning. A typical order: effects and blur, instance counts, supersampling and resolution, particles, update frequency, and last the feedback that carries state. Prefer fidelity scaling to dropped interaction frames. Separate offline render cost from runtime frame cost; a shot that renders in minutes says nothing about the interface.

An adaptive governor changes quality levels from observed frames. Define the levels (`governor.levels` with a `cost_scale` each), degrade after a few consecutive overruns (`degrade_after`) and recover only after a longer run of comfortable frames, under 80 percent of the budget (`recover_after`). Degrading fast and recovering slowly prevents flapping; the simulation reports switches per second and warns above one. The same two-threshold idea stabilises any switch that a camera or deformation can cross repeatedly (a level-of-detail change, edge detection, a state toggle): use separate switch-in and switch-out thresholds, a persistent attachment, or smoothing, and test paths that cross the boundary again and again.

## 3. Spend cost where the eye is

Give more update rate, simulation detail, shadows and filtering to what has higher perceptual significance (the focal object, near, moving, text-bearing) and less to what is distant or peripheral, then check the result under the actual budget. Treat the significance as an input, not a guess made once.

Periods of simultaneous motion drive cost spikes. Give `frame_scheduler_sim.py` the authored tracks (`start_ms`, `end_ms`, per-frame `cost_ms`, `significance`). It sweeps their starts and ends (intervals are half-open, so a track that ends where another starts does not overlap it), lists each period with its active tracks, the summed cost and the peak, and for periods over budget names the lowest-significance tracks to shed first. Decide the boundary, zero-length and repetition rules before counting. Then change start offsets, durations, grouping or emphasis; a track count alone is not a measure of attention or render cost.

## 4. Build cost tiers for a look

- Measure render, memory, compilation, texture and output-pass costs under representative worst conditions (the heaviest view, the most layers, a cold cache), then build cheaper baked, cached, culled or simplified tiers that keep the cues.
- Find the smallest set of cues that still reads: remove material cues one at a time on target geometry, ask viewers to name the substance and scale, and compare equal-value greyscale versions to see what depended on colour. Restore the least that works, under the intended light and motion.
- Split texture into broad, intermediate and fine bands and toggle them at the final size, distance and cadence; the bands that cannot be seen cost without paying.
- Check material parameters under varied lighting. Implausible albedo and reflectance can be hidden by flattering light; tell accidental instability from a purposeful stylised response.
- When materials are exchanged between tools, move the portable core, keep the specialist extensions you need, and compare reference renders in each target; a file that loads is not a material that matches.
- Share geometry across instances (store the transform, stable identity and attributes per instance; make geometry unique only where a local edit cannot stay an instance operation). Place instances with density masks, exclusions, clusters, scale and orientation ranges, contact conditions and explicit local overrides, and compare against a sparse version and a hand-placed focal area. Reuse strips of detail through trim sheets or atlases across compatible geometry, checking scale and the joins between strips.
- Apply expensive stylised filtering (painterly, large-kernel) selectively by depth or importance, and compare shape, depth and motion with the unfiltered result.

## 5. Probe the extremes

Push the system above and below its normal magnitude and across compressed and extended time (a 10-second animation in 2 seconds, a 100 times larger list, a very slow device), then combine the dimensions that plausibly interact. Note the first function that is lost, the cost that becomes dominant, and the usable range. Change the construction where those failures affect intended use.

## 6. Deliver within the network and storage the user has

Choose media variants and bounded downloads, cached and offline states, and graceful replacement when a resource arrives late or fails. Use variants when devices differ in screen size or decoding capacity; a bounded download when the motion is long or optional (show a poster, fetch on request); and a cached or offline state when people return to the same content or may lose the connection mid-task. Test on the real constrained connection and device. Check each delivery setting against the master: encode and resize representative motion, then look for lost or thickened lines, closed gaps and blocky grain, adjust the source treatment or output settings, and rerun the actual export. For vector animation, remove unused resources, reuse shared assets, limit coordinate precision, simplify paths and drop redundant keyframes, then compare rendered geometry and timing with the retained original. Normalise image orientation and decide, for the delivery, which metadata to keep, so the stored pixels and the metadata do not contradict each other.

## 7. Provide fallbacks that keep the meaning

Define alternatives for environments that lack a capability (no WebGL or canvas, a static or vector or reduced version) so that essential state and the main action survive, not just an error message. Detect capability by testing it, not by the presence of an API. Keep deterministic capture modes (fixed time, seeded randomness) separate from live wall-clock animation where screenshots and exports must reproduce states.

## 8. Validate on the target

Offline previews misrepresent real-time behaviour. Run on the target engine, platform and device, and sweep the conditions the viewer will meet: light, distance, streaming and level of detail, temporal sampling, display modes (including wide-gamut and low-brightness modes) and, for headsets, stereo and peripheral legibility. Record limitations as belonging to the device they were observed on.

## 9. Test the lifecycle

Exercise context loss, tab hiding, offscreen pause, slow frames, cancellation, asset failure and reinitialisation. Confirm each recovers to a valid state and that the reduced-motion path still works (`scripts/reduced_motion_state_map.py`).

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Fine on average, janky in use | Spikes, not the mean | Look at p99 and the worst frame |
| Quality flips every second | Governor thresholds too close | Degrade fast, recover slow |
| LOD or edge switches flicker at a boundary | One switching threshold | Separate switch-in and switch-out thresholds |
| Cost spikes at certain times | Many tracks overlap | Sweep tracks; shed or stagger |
| Cheaper tier looks wrong | Dropped a needed cue | Restore cues one at a time |
| Fallback is an error page | Fallback removes the action | Keep state and action in the fallback |
| Works on the desk, fails in the field | Different device or network | Test on the target |

## Completion checks

- [ ] The budget is stated for the slowest target refresh rate, net of fixed cost, with the stage each number covers.
- [ ] The degradation order, governor thresholds and switch hysteresis are defined.
- [ ] Cost follows perceptual significance; overlapping tracks were swept.
- [ ] Cheaper tiers keep the smallest cue set that reads.
- [ ] Delivery was tested on the constrained network and device; encodes were compared with the master.
- [ ] Fallbacks preserve state and action; lifecycle and reduced-motion paths ran.
- [ ] Measurements and tests not run are marked NOT RUN.
