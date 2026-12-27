# Phase 7: rendering

Render natively and converge at one declared boundary.

Each owner renders with its own backend; do not invent a universal scene model. Converge at the boundary declared in the plan:

- **Raster or video output.** Write the frames as one numbered sequence with `frame_export.py sequence`, whose timing manifest declares the alpha and colour interpretation. Check the folder with `sequence_qc.py frames` and hash it with `sequence_qc.py manifest` into `07-rendering/manifest.json`, so a later rollback or partial re-render is exact. The frame readers tested (`frame_export.py`, `contact_sheet.py`) do not decode EXR, so convert EXR renders to PNG or 16-bit TIFF first and record the tool, transfer function and bit depth.
- **Native vector or runtime output** (SVG with SMIL, Lottie, CSS or JS, an engine build). The owning specialist's build is the deliverable. Capture frames from it for review.

**Render the hardest frames first**, at full size: the fastest move, the densest composition, the middle of each transition, the smallest type. Look at them before spending time on the rest. Then render the whole piece in the background, logging to `logs/`, in separate frames or chunks so that a failure costs one part. When a cloud-render skill is installed and the render would tie up the person's machine, use it for the full render; the local test frames stay the reference its output is compared with.

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| raster or video output, or layers from more than one source | `compositing-and-encoding` | layer order and mattes → `layer-order-masks-and-mattes`; alpha and edges → `matte-edge-and-premultiplication`; export fidelity → `svg-raster-format-and-export-fidelity`; diagnostics and rollback → `render-diagnostics-rollback-and-qc` | `alpha_composite.py check`, `composite_effects_builder.py`, `frame_export.py sequence`, `sequence_qc.py frames`, `sequence_qc.py manifest` |
| always | `developing-looks` | supersampling, thin features, sample budgets → `renderer-sampling-and-supersampling`; the lock across shots → `look-lock-display-proof-and-handoff` | `supersample_proof.py plan`, `supersample_proof.py phase`, `look_lock.py signature` |
| a 3D render | `animating-in-3d` | shutter, temporal samples, convergence → `temporal-sampling-motion-blur-and-render-convergence` | `render_sampling_budget.py` |
| more than one colour space, or a view transform | `grading-colour-and-light` | the transform chain → `colour-management-proof-and-delivery`; view transforms → `hdr-wide-gamut-and-display-transforms` | `colour_pipeline_audit.py graph` |
| an external model or renderer runs | `generating-with-ai` | adapters into the pipeline → `production-adapters-and-debugging` | `renderer_adapter.py`, `generation_run_manifest.py` |
| native SVG with SMIL, or Lottie | `designing-motion-graphics` | declarative delivery and resources → `declarative-svg-and-lottie-delivery` | `svg_resource_pack.py check`, `lottie_assemble.py check`, `lottie_assemble.py render` |
| a browser or runtime deliverable | `making-motion-interactive` | frame intervals, controlled capture → `runtime-diagnosis-and-capture` | `browser_frame_capture.py`, `frame_scheduler_sim.py` |
| a linear piece with a `lock.json` | `coordinate-motion` | whether every locked cut, hit and hold lands where the lock put it, in frames | `cut_detect.py` with `--lock 05-experiment/lock.json` on the rendered frames or file, then `review_sheet.py` with `--lock` to see each event |

Keep renderer source in `07-rendering/source/`, editable and runnable.
