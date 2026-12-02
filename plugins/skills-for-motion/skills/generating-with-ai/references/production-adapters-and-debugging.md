# Production Adapters and Debugging

Use this reference when generated output must enter an actual renderer, compositor, frame sequence, browser capture, cache, editorial timeline or encoded media format.

## Treat generation output as production input

Before adapting, record the facts the receiver needs:
- frame count, frame rate or per-frame durations;
- canvas, pixel aspect and crop;
- colour interpretation and alpha convention;
- file sequence naming/order;
- camera or coordinate basis where spatial data travels;
- model/runtime settings only where they affect regeneration;
- source shot/cut identity where editorial timing owns the range.

Do not call a generated preview production-ready until the receiving path can decode and use it under the intended timing and colour/alpha semantics. When the receiver needs a different canvas, channel depth, colour interpretation or alpha convention from what was written, convert once from the full-quality source: resample once to the declared canvas, convert colour through a stated profile rather than relabelling it, convert straight and premultiplied alpha explicitly, and where the receiver cannot hold the source precision say that precision is lost and where. Write each declared target as its own output, leave the source untouched, then decode each output and compare it with the source on the first and last frames and a frame with transparent edges for size, colour and edge fringe.
## External renderer/model adapter

`scripts/renderer_adapter.py` executes an explicit external command under a bounded environment, timeout and output directory. Use it only when the user/project has already authorised that renderer/model command.

Validate the returned result contract and inspect the actual output files. A successful subprocess exit does not prove frame completeness, visual correctness or model quality. Refuse paths that escape the output root, excessive file counts/bytes and malformed result contracts.

Do not forward secrets by default. Whitelist only environment variables the invoked backend actually needs.

## Ordered frames and timing

Preserve frame identity separately from presentation duration. Holds can be one stored frame with a longer exposure rather than duplicated files where the format supports it.

When quantising high-resolution timing to a coarser encoder timebase, preserve important boundaries and compare decoded durations. Generated frames should not silently acquire a different pace merely because an encoder rounds delays. Merge neighbouring frames into one longer exposure only when their pixels are identical and no cut, cue or transition boundary falls between them. Before export, list every exposure as a start and an end in the output timebase and confirm that the starts rise in order with no gap or overlap and that the last end equals the intended duration.
## Rebuild flattened/generated targets when editability matters

If a generated or flattened look must be revised repeatedly, reconstruct the required elements as controllable layers or scene components with explicit animation method, colour/alpha interpretation, resolution and camera coverage. Do not keep repainting a hidden model artefact when an editable production representation is now required.

When images are linked rather than embedded, resolve/package the dependencies the target renderer actually needs and size raster assets for their greatest intended sampling footprint.

## Raster delivery and loop cuts

For APNG or animated WebP, preserve the full-colour generated source until the format-specific encode. For animated WebP choose lossless when small text, identity details or soft alpha edges must survive exactly, and lossy only when the decoded comparison against the source shows no change in those details at a size the host accepts; confirm that the target player handles animated WebP before choosing it, and remember that a lossless file cannot restore colour an earlier palette step already removed. Declare alpha, frame exposure, blend/disposal where relevant and play count; decode the output and inspect the composited sequence rather than trusting requested metadata. Generated frames are normally full canvas, so write each as a full replacement of the canvas (replace blend, no disposal) and use over-blending only when the encoder stores just the changed region of each frame on top of the previous one, with the disposal set so that the next frame starts from the right canvas; then rebuild the composited frames from the decoded file and check that the frame count and summed delays match the intended duration and that transparent areas clear instead of accumulating.

Compression can change small generated texture, text and identity details. Compare the decoded result, not only file size. To find which stage changed the pixels, separate the transform or mapping (reversible apart from rounding), the quantisation (the irreversible step, with chroma subsampling or palette reduction where the format uses them) and the symbol coding (it changes file size only). If decoded pixels differ from the source, a quantisation-type setting is responsible, so change that setting and decode again; if only the size moved, the change was coding alone and nothing visible should differ. Check by decoding each setting and differencing it against the source over small text and identity details. Artefacts already baked into a source are repaired by the compression-artefact cleanup named in `references/segmentation-restoration-and-local-repair.md`, not by re-encoding. A byte-size anomaly can locate a suspicious frame but is not a quality score. To use it, compare each frame's encoded size with the median of a like series (same encoder settings and frame type): a frame far larger or much smaller than its neighbours may be repeated, blank or encoded differently, so decode it and its neighbours and look at them; size also moves legitimately at keyframes, scene changes and with content complexity, so never accept or reject a frame on size alone.

For GIF or another limited-palette branch, build the palette from representative sequence content including rare but important states, choose dithering for the intended texture and inspect temporal colour stability after decoding. Do not quantise full-colour source frames before APNG/WebP merely because one GIF path needs a palette.

A loop cross-dissolve is a separate repair option when doubled content is acceptable: choose the overlap deliberately, account for the shortened cycle and inspect alpha, luminance and texture motion through the blend. Do not use it to hide an event that is causally non-repeatable.

When a generated sequence lacks a clean final return, search an admissible late time range for candidate frames similar to the intended opening state, retain each candidate's real presentation time, then inspect direction, speed, exposure and narrative continuity around the proposed cut. Still-pair similarity alone does not make a seamless loop.

## Browser and realtime capture

When browser-rendered generative motion must be captured, fix viewport and output scale, seed applicable randomness before scene initialisation, wait for assets/layout, seek through a renderer-supported logical-time interface and wait for the requested frame to finish before capture.

A screenshot loop driven by wall-clock sleep is not a controlled frame renderer. Preserve the browser/runtime version when it materially changes output.
## Caches, scene interchange and retiming

Long generated/learned transformations should be resumable from stable input/settings identity without overwriting source media or reusing stale output. `scripts/generation_run_manifest.py` can bind actual input/output files to hashes and minimal run settings; it is a cache/reproduction aid, not a claim that a creative decision is proven.

For stateful simulation or learned rollout caches, restart only from a valid initial/checkpoint state and regenerate in dependency order. Invalidate downstream caches when model, control, topology, source range or other state-defining inputs change, and verify that the requested frame/state range actually exists before rendering or retiming.

When generated motion is moved into 3D or simulation, select an interchange representation from what the receiver must retain. Bake unsupported controls at sufficient temporal samples while keeping the editable source. Reimport and compare transforms, deformation, camera and timing.

If editorial changes the cut, establish exact cut/version and affected shot ranges. Remap generated anchors, masks, camera/performance state and source media by shot/event ownership; do not shift every generated cue by one global offset. First classify each changed shot as trimmed, moved, replaced or retimed, and read each range's frame rate, whether the cut counts drop-frame timecode and whether its end frame is inclusive: shift anchors for a move, revalidate the new first and last frames for a trim, regenerate for a replacement and apply the retiming rule in `references/long-horizon-drift-and-control.md` for a retime, then compare the first and last frame of every remapped range with the new cut's boundary frames.

## Display safety and repeated playback

If generated motion contains rapid luminance/colour changes, test the actual displayed area, frame timing and applicable flash criteria rather than judging from a few stills or an average brightness trace. Correct the triggering sequence and retest the delivered representation.

Watch repeated generated loops in the real surrounding page/scene. A technically closed seam can still create an exhausting focal event, changing palette or unstable region; shorten, quiet, rephase, stop or replace nonessential repetition when the repeated experience fails.

## Compositing boundaries

Generated foregrounds need the same alpha discipline as other image layers. Keep straight/premultiplied conventions explicit, preserve fractional coverage, despill only contamination, and extend foreground RGB beneath transparent edges when later filtering requires it.

Stop adapter work when the receiver can reproduce the intended timing/state, actual generated files were inspected after transformation, and any model, host or format behaviour not tested is left explicit rather than inferred.