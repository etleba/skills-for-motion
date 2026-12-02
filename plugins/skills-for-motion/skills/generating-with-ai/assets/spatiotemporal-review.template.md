# Spatiotemporal Generated-Motion Review

Use this when the generated result must hold together across time, viewpoints or editable scene representations.

## Component invariants

| Component | Invariant | Allowed change | Failure signature | Owning control |
|---|---|---|---|---|
| subject identity |  |  |  | reference / explicit asset |
| geometry/topology |  |  |  | depth / mask / proxy / scene |
| count/object identity |  |  |  | prompt / tracks / explicit objects |
| text/symbols |  |  |  | deterministic text / local repair |
| material/colour |  |  |  | material/palette reference |
| world/background |  |  |  | spatial reference / scene |
| camera |  |  |  | camera path / reference |
| motion/causal state |  |  |  | anchors / trajectory / simulation |

## Multi-view or volumetric treatment

**Underlying spatial representation:**

**Stylisation/generation mechanism:**

| View | Silhouette/structure | Style attachment | Depth/internal read | PASS / WARN / FAIL / NOT RUN |
|---|---|---|---|---|
| primary |  |  |  |  |
| alternate 1 |  |  |  |  |
| alternate 2 |  |  |  |  |
**Can the result actually be reused as a volume/spatial scene, or is it only a set of styled views?**

## Learned/reconstructed scene representation

**Representation:** radiance field / Gaussian / implicit-SDF / canonical+deformation / explicit proxy / other

**Required edit:** novel view / geometry edit / relight / collision / retime / interchange

**Camera/scale calibration:**

**Held-out view result:**

**Persistent object/motion identity result:**

**Explicit proxy/fallback if representation cannot support the edit:**

## Temporal correspondence

**Registration/optical-flow use, if any:**

**Occlusion/weak-texture limitation:**

**First divergence frame/time:**

**Correction applied at owning component:**

## Character/performance

**Phrase/stress/gaze/contact/weight anchors preserved:**

**Inference artefacts distinguished from deliberate asymmetry/secondary action:**
## Generated foreground integration

**Segmentation versus fractional matte need:**

**Straight/premultiplied convention:**

**Despill and transparent-edge RGB treatment:**

**Destination backgrounds checked:**

## Temporal boundaries and delivery

- [ ] First, middle, last and first-divergence frames inspected.
- [ ] Required dynamic motion remains present; consistency was not achieved by freezing it.
- [ ] Multi-view claims were tested from more than one relevant camera.
- [ ] Learned scene claims match the representation's actual editability.
- [ ] Text/count/identity were checked through their authoritative representation.
- [ ] Mask/matte edges were checked through motion and compositing.
- [ ] Loop/retime/editorial boundaries were rechecked after any range change.
- [ ] Actual exported/encoded result was inspected in the receiving context.

**Remaining unsupported representation or model behaviour:**
