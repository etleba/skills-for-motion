# Material, Composition and Style Experiments

> **Load when:** varying material, composition, graphic treatment or style while holding the rest fixed; describing a material through its motion; building a tonal drift; or checking that a surface variation does not repeat at scale.

## Choose a material hypothesis

Define what the material should imply (rigid, brittle, viscous, fibrous, elastic, digital, paper-like, luminous) and which cues carry it: surface, deformation, lighting, edge, texture and temporal response together. Material identity rarely comes from one parameter. Include deliberately non-physical candidates when they serve the concept. Describe the surface in three frequency bands so you know where to look: low-frequency atmosphere (large tonal shifts), mid-frequency description (the pattern that says what it is made of), high-frequency finish (grain, scratches). A full-frame noise, glow or blur is a treatment to justify, not sophistication.

## Controlled wedges

A wedge varies a small set of parameters (roughness, scale, deformation, emission, texture frequency, damping, lighting) in steps, with geometry, camera and timing fixed, so one relationship is isolated. Render representative motion: a still wedge hides temporal sparkle and swimming.

Procedure: pick the parameter; bracket it from a clearly too little to a clearly too much to find the useful range and its failure edge; then retest interactions. `python experiment_design.py` designs the runs (an `oat` design brackets each factor; `factorial` tests an interaction) and measures real frames, and the experiment-design reference reads the effects. For parameters that change look rather than motion, render the wedge at the delivered size and compare the decoded frames side by side with `python variant_sheet.py sheet`.

Compose material with graphics: check contrast against type and marks (name each type-on-material colour pair with `--pair` on `python delivery_stress.py ambient` to read its contrast in the proof and under room conditions), hierarchy, edge cleanliness and small-size behaviour (compare the candidates on a `variant_sheet.py sheet` at the delivered size). Decide whether texture lives in object space, world space or screen space and keep that rule through the motion; screen-space texture over moving geometry swims. Use a change of material as a narrative event only when the cause is legible.

## Variation across scale, anchors and interruptions

Procedural surface variation needs bounded multiscale structure, stable per-asset anchors and authored interruptions, then an inspection of repetition at environment scale, where a single seed, phase or frequency tiles visibly.

- **Several spatial scales:** combine a broad pattern, a mid-scale one and fine grain, with their amplitudes falling with scale. One scale shows as a repeating texture.
- **Stable per-asset anchors:** give each asset its own seed and offset, keyed by identifier, so a change elsewhere does not shift it and two instances do not match.
- **Authored interruptions:** scratches, patches, stains at chosen places break the procedural regularity on purpose.
- **Inspect the wide shot:** repetition appears when many assets are visible at once. Look at the environment, not the asset.

`python instability_probe.py apply --input frames/ --operator warp --amplitude 2 --param kind=liquid` and `boil` with `lattice` and `period` rehearse bounded multiscale variation on real frames; `python loop_field.py field` shows what repetition across many instances does to attention.

## Tonal drift

A tonal drift changes a small set of environmental or sensory cues gradually while another channel keeps its original register, so the audience notices a growing discrepancy: a cheerful voice over a room that slowly cools; steady music while the light turns. Choose the cues that drift (colour temperature, density of shadow, a background sound) and the one that holds. Control cue strength and accumulation so the point at which the discrepancy is noticed is the point you intend; keep some ambiguity so it is felt before it is understood. Test it by showing the sequence to someone who does not know what changes and asking when they noticed. A drift that is perceptible from the first frame is a different effect; one never noticed has no cue strong enough.

## Select for robustness

Review the candidate through compression, blur, the target display, reduced fidelity and repeated motion. Prefer the direction whose identity survives the production path. `python delivery_stress.py` tests a palette and ambient conditions. Record the chosen ranges, invariants and anti-rules in the production specification, not every rejected test.

Controlled instability, which varies edge, timing, registration or texture while a declared invariant holds, has its own method in the controlled-instability reference.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| A material chosen from one hero render | static view | render motion; wedge in time |
| Texture swims over moving geometry | screen-space texture | object or world space |
| A wedge misattributed | light and material changed together | one variable at a time |
| Fine detail collapses after encoding | frequencies beyond the delivery | judge on the decoded file |
| The environment looks tiled | one scale, one seed | scales, per-asset anchors, interruptions |
| A drift is noticed at once or never | cue strength wrong | tune accumulation; test with someone |

## Completion checks

- [ ] A material hypothesis links appearance and temporal response.
- [ ] Wedges isolate variables enough to learn from them, and were rendered in motion.
- [ ] Repetition was inspected at environment scale.
- [ ] The chosen look survives compression, the target display and repeated viewing.
