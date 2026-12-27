# Phase 8: delivery

Encode, decode what was written and compare it with the master.

Encode deliberately from the validated frames with the encoder the file's row names. Several skills also write MP4 from their own tools (`editorial_motion_builder.py`, `layer_block.py`, `chart_transition_render.py`, `delivery_variants.py encode`); use those for that skill's own outputs and review files. Decode what was written and compare it with the master, because what ships is the decoded file, not the intended frames. Then write the note.

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| GIF, APNG or WebP output | `compositing-and-encoding` | codec and host effects → `svg-raster-format-and-export-fidelity` | `frame_export.py apng`, `frame_export.py webp`, `frame_export.py gif`, `quality_metrics.py ssim` against the master, `sequence_qc.py inspect` on each delivered image file |
| any video output, before the encode | `compositing-and-encoding` | what the codec does to representative frames → `svg-raster-format-and-export-fidelity` | `frame_export.py delivery-test` |
| any video output (MP4, WebM, ProRes) | `grading-colour-and-light` | matrix, range, transfer tags and read-back → `colour-management-proof-and-delivery`; PQ or HLG → `hdr-wide-gamut-and-display-transforms` | `colour_delivery.py encode` (writes, reads back and compares); `hdr_delivery.py encode` and `hdr_delivery.py stats` for HDR |
| always | `coordinate-motion` | every delivered file against `08-delivery/delivery-spec.json`: container, codec, size, exact rate, frame count, alpha in use, colour tags, loop count, faststart, size limits, sound | `delivery_spec.py`, with `--md` for the delivery note; `footage_probe.py` on the outputs |
| sound ships with it | `coordinate-motion` | integrated loudness and true peak against the spec's target, silence, channel faults, length against the picture | `loudness.py` |
| it goes into someone else's edit or page with transparency | `coordinate-motion` | straight alpha, matrix and tags, proven by decoding the written file | `overlay_export.py` |
| drawn or exposure-sheeted frames | `animating-frame-by-frame` | delivered timing against the sheet → `frame-sequence-palette-and-delivery` | `sequence_encode.py encode`, `exposure_sheet.py read` |
| logo aspect or duration variants | `animating-logos` | manifests, variants, static partners → `delivery-variants-and-handoff` | `delivery_variants.py` |
| a compact file family for READMEs, docs or apps | `animating-icons-and-badges` | packaging and the embed snippet → `embedding-packaging-and-delivery` | `validate_badge_bundle.py` (set `require_static_pair` to false unless a static partner was asked for) |
| an interactive or runtime deliverable | `making-motion-interactive` | budgets, degradation and target validation → `runtime-performance-fallback-and-qa` | `latency_budget.py`, `frame_scheduler_sim.py` |
| it goes to an editor | `structuring-and-editing` | timecode and interchange → `timecode-editorial-interchange-and-conform` | `edit_interchange.py`, `timecode_conform_lint.py` |
| it must follow a changed cut | `structuring-and-editing` | comparing versions and moving work → `reconform-cut-diff-and-turnover` | `cut_diff.py diff`, `cut_diff.py migrate` |
| sound, speech or haptics ship with it | `syncing-to-sound` | channel loss, loop and playback checks → `multisensory-review-and-delivery` | `av_sync_audit.py` |
| data values appear on screen | `animating-data` | reading delivered pixels back → `verification-accessibility-and-handoff` | `frame_value_readback.py` on the decoded delivery |
| always | `developing-looks` | the look proofed through the delivered chain and target displays → `look-lock-display-proof-and-handoff` | `output_proof.py proof` on the delivered files, `output_proof.py coverage`; `look_lock.py regress` when anything changed after approval |
| accessibility is requested | `making-motion-accessible` | only the requested forms: flash rules → `photosensitive-flicker-and-flash-safety`; reduced motion → `reduced-motion-equivalence`; pause, stop and hide → `user-control-pause-and-repetition`; motion exposure → `vestibular-spatial-comfort`; alt text, captions and description → `essential-information-captions-and-actions`; proving the delivered file → `implementation-handoff-and-proof` | as requested: `flash_luminance_audit.py` on the decoded delivery, `motion_exposure_audit.py`, `inclusive_motion_builder.py reduce`, `inclusive_motion_builder.py compare`, `inclusive_motion_builder.py snippet`, `caption_text_timing.py`, `reduced_motion_audit.py`, `rendered_state_check.py page` |

When a reduced or static form is requested, it is a composed state that carries the complete idea, never an arbitrary frame; requested alt text is reviewed once and reused unchanged. `delivery-note.md` lists the files, sizes, durations, frame rate, play policy, colour and alpha interpretation, the location of the editable source, any requested accessible forms, any agent-chosen decisions with their alternatives, and everything `NOT RUN`.
