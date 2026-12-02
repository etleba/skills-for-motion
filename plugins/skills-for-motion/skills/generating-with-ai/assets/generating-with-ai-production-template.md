# Generating with AI Production Workbench

Use this for one concrete generated shot, sequence, restoration or model-assisted motion task. Delete sections that do not apply.

## 1. Required result and representation

**Audience/production job:**

**Hard constraints:**

**Allowed invention/change:**

**Chosen route:** text-to-image/video / image-to-image/video / video-to-video / conditioned generation / segmentation / restoration / explicit 2D-3D fallback

**Why this route exposes the required control:**

**Backend/model actually available:**

**Unavailable optional dependency/model and fallback:**

## 2. Prompt and conditioning contract

**Subject and identity-bearing details:**

**Action/state change:**

**Camera/viewpoint:**

**Environment/spatial relations:**
**Exact text/counts:**

**Invariants:**

**Allowed changes:**

**Observed model defaults that conflict with the direction:**

**Negative constraints tied to observed failures:**

| Reference | Role | What it controls | What it must not transfer |
|---|---|---|---|
|  | identity / composition / palette / material / pose / depth / temporal-state |  |  |

## 3. Temporal structure

**Timebase / frame rate / range:**

| Anchor | Time/frame | Role/event | Invariants | Allowed change | Reference/control |
|---|---:|---|---|---|---|
|  |  |  |  |  |  |

**First/last/loop relationship:**

**Between-anchor failure to inspect:**

**Editorial shot/cut identity:**
## 4. Long-horizon roles

| Track/region | Static / dynamic / camera | Intended behaviour | Drift/path limit | Visibility notes |
|---|---|---|---|---|
|  |  |  |  |  |

| Checkpoint | Static state | Dynamic action | Camera state | First divergence / correction |
|---|---|---|---|---|
| early |  |  |  |  |
| middle |  |  |  |  |
| late |  |  |  |  |

**Seed/initial-condition variation that matters:**

## 5. Segmentation and local repair

**Target region:**

**Prompt/mask candidate:**

**Mask defects to refine:** omitted part / wrong object / holes / thin structure / temporal identity / fractional-edge need

**Repair route:** deterministic processing / learned restoration / local regeneration

**Protected content:** text / identity / geometry / count / material / contact / other

**Adjacent-frame boundary check:**
## 6. Image comparison and semantic fidelity

**Reference/candidate alignment and colour interpretation:**

**Metric and exact implementation, if used:** LPIPS / DISTS / PSNR / SSIM / no-reference / task-only

**Input normalisation/preprocessing:**

| Semantic gate | Required state | Observed state | PASS / WARN / FAIL / NOT RUN |
|---|---|---|---|
| exact text |  |  |  |
| identity |  |  |  |
| count/geometry |  |  |  |
| causal/event state |  |  |  |

**Sequence frames sampled:** early / middle / late / first divergence / boundary

## 7. Spatial, character and simulation handoffs

**Generated scene representation:** 2D / 2.5D / explicit 3D / radiance field / Gaussian / implicit / dynamic learned scene

**Required downstream control:** novel view / geometry edit / relight / collision / retime / interchange

**Held-out view or explicit-proxy fallback:**

**Character contacts/gaze/phrase/performance anchors to preserve:**

**Simulation/cache event/state that remains authoritative:**
## 8. Candidate comparison and iteration

**Hard gates before ranking:**

| Candidate | Hard gates | Distinct trade-off | Pareto retained? | Weighted view, if useful |
|---|---|---|---|---|
|  |  |  |  |  |

**Single mechanism changed for next iteration:**

**What observation would make another generation worthwhile:**

## 9. Run, renderer and delivery

**Run ID / backend / model / seed/settings needed for regeneration:**

**Actual input/output paths:**

**External renderer command/contract, if used:**

**Output frame timing / colour / alpha / crop:**

**Encoded format and decoded timing check:**

**Target host/player:**

## 10. Final checks

- [ ] Hard constraints survive actual generated output.
- [ ] Invariants and intended changes are both present; stability was not achieved by freezing required motion.
- [ ] Early, middle, late and difficult transition frames were inspected.
- [ ] Exact text/count/identity claims were checked directly rather than inferred from a perceptual metric.
- [ ] Segmentation/restoration changed only the intended region and neighbouring frames remain coherent.
- [ ] Learned-metric execution is marked `NOT RUN` where the actual dependency/model was unavailable.
- [ ] Generated foreground alpha/edge treatment was checked over the destination background where relevant.
- [ ] 3D/character/simulation/editorial owners received the state they need rather than an opaque plausible render.
- [ ] Actual produced files were reopened/decoded after renderer or format conversion.
- [ ] A generated/reconstructed depiction is not presented as factual evidence of an unobserved external-world state.

**Remaining model/host uncertainty:**

**Production facts the next practitioner must preserve:**
