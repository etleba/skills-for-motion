# Composite and effects worksheet

Fill this in for one shot or one deliverable. Delete what the job does not need; the order follows the order of work. Commands are the Skill's scripts; each line should end up with a result, not a promise.

## 1. The shot and the delivery

- What the composite must do, in one sentence:
- Delivered as (format, size, frame rate, duration, alpha, colour space, host or player):
- What must stay legible (faces, text, contacts, a product, thin lines):
- Reference or previous version to compare with:

## 2. Inputs

| Input | Source and frame range | Size | Alpha (straight or premultiplied) | Colour space and bit depth | Checked with |
|---|---|---|---|---|---|
| plate | | | | | `sequence_qc.py frames --expect`, `alpha_composite.py check` |
| element 1 | | | | | |
| mattes and passes | | | | | |

Facts the files must agree on: canvas, orientation (`geometry_transform.py orient`), lens model, frame rate.

## 3. Mattes and edges

- Matte source and method (key, trimap and matting, refinement, model mask, existing alpha):
- Unknown band width, thresholds, region and protected core:
- Spill removal (screen colour, method, protected hues):
- Edge colour extended before any filter or resize (`alpha_composite.py edge-extend`):
- Matte chatter over the sequence (`matte_extract.py chatter`):
- Matte viewed over dark, light, mid and saturated backgrounds:

## 4. Geometry, tracking and lens

- Transforms (matrix operations, pivots, `geometry_transform.py matrix` output checked on known points):
- Track: region, model, reference frame, status counts, weak and lost frames and what was done (`registration_flow.py track`, `residuals`):
- Pinned layers and holdouts (`geometry_transform.py pin`):
- Lens: model, undistort, composite, redistort, overscan:
- Registration or stabilisation (`registration_flow.py register`, `stabilise`):

## 5. Layer stack

| Layer (bottom first) | Source | Blend | Mask (kind, space, feather) | Matte | Offset and opacity keys |
|---|---|---|---|---|---|
| | | | | | |

- Blend space (linear light, or encoded to match a host):
- Order tested (`composite_effects_builder.py stack --compare-order`), result:
- Masks written and viewed at start, middle and end of each move (`--save-masks`):

## 6. Integration and colour

- Black and white levels, white balance, exposure and contrast matched to the plate:
- Grain, blur and edge softness matched; shutter (angle, samples):
- Light wrap, contact shadow, rim, atmosphere (`composite_effects_builder.py light-wrap`):
- Gamut and range: float kept until, mapped by, clipped fraction:
- Colour checked on a neutral surround, the real surround and the target display:

## 7. Effects and treatments

- Effect specification (lifecycle, forces, shape, edge, colour, timing, interactions, holdouts):
- Passes received and their conventions (colour, alpha, emission, depth, vectors, IDs):
- Protected regions and how (holdout matte, emission, density keyed down at the key moments):
- Stylised treatment (hatch, halftone, plates, painterly smoothing, stamps, scanlines, pigment) and its parameters (`stylise_treatments.py`):
- Marks anchored to the surface or the screen, and why:

## 8. Time

- Cadence, holds and exposure schedule:
- Echo or trail (count, spacing, decay, mode):
- Loop: period and phase, seam method (crossfade overlap and curve, hidden reset and cover, return frame), seam step and doubling measured:
- Retiming (source time to output time, blur and velocity updated):

## 9. Repair and filters

- Noise measured (`denoise_filters.py estimate`) and filter chosen for it:
- Compression artefacts removed before any magnifying step (`restoration_ops.py deblock`):
- Deblur or upscale, with the model and its check against the source:
- Sharpening last, after the final resize (`frequency_ops.py sharpen`), compared at 1x and 4x:

## 10. Export

- Sequence with explicit timing and declared alpha (`frame_export.py sequence`):
- Conversion (canvas placement, depth, encoding, alpha) and the decoded check (`convert`):
- Retime to the target clock and drift (`retime`):
- Format files written (`apng`, `webp`, `gif`) and what the decode says (worst error, delays, plays):
- Delivery settings tested through the real codec (`delivery-test`: PSNR, SSIM, lost edges, blocking, chroma), clip played on the target:

## 11. Quality and rollback

- Revised against previous (`quality_metrics.py diff`), the changes that were intended and the ones that were not:
- Metrics, each with its channels, space, region and reference (`psnr`, `ssim`; `niqe` and `brisque` only with a model):
- Frame series checked (`sequence_qc.py frames`): gaps, size outliers, static regions:
- Manifest of the known-good render (`sequence_qc.py manifest build`) and the frames re-rendered against it (`manifest check --against`):
- Long jobs run resumably (`frame_export.py batch`):

## 12. Build commands

Paste the exact commands run, in order, with their inputs and outputs, so the result can be rebuilt.

```text

```

## 13. Checks run

| Check | Result (PASS, WARN, FAIL or NOT RUN) | Receipt or file |
|---|---|---|
| | | |

Anything not run, and why:

## 14. Delivery

- Files, names and locations; static or reduced variants and fallbacks:
- Hosts, players and devices tested, and the ones not tested:
- Open decisions for the client:
