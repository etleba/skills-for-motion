# Target Frames and Production Handoff

> **Load when:** selected visual development is being passed to modelling, rigging, layout, animation, lighting, compositing, motion graphics, fabrication or print; a production packet has to be written; or someone must check that another team can reproduce the look from what was handed over.

## Contents
- What the next department needs
- Packets by kind of asset
- Normalise and verify
- Prove the handoff by reproduction
- Print from motion work
- Tools
- Failure signatures
- Completion checks

## What the next department needs

A handoff exists so another practitioner can continue the work without reconstructing it by eye. Give them:

- **Selected target frames** with the binding qualities labelled (framing, value structure, edge treatment, palette, material, detail, lens, effect behaviour) and the layered build of every critical component (`style-frames-as-temporal-hypotheses.md`).
- **The rules**, written as relationships with ranges, examples and counterexamples (`visual-thesis-and-world-rules.md`, `shape-language.md`, `edge-language.md`, `detail-hierarchy.md`, `value-structure-and-read-order.md`): shape and proportion bands, edge dialects by depth and role, detail tiers, value and colour structure, palette and material assumptions.
- **Motion-ready states and permitted cheats:** what may deform and by how much, which views are authoritative, where the design is allowed to cheat the camera.
- **Which things are fixed, preferred, optional or unresolved**, so receivers know where they may use judgement.
- **Representative range,** not only the hero: the smallest size, an extreme pose or deformation, a dense composition, an alternate background, and a motion proof. Unresolved failures stay visible and are not hidden behind a flattering image.

Keep research inventories, rejected-route histories and process records out of the handoff. A downstream department needs rules, examples and limits, not the story of how they were found; a rejected direction is kept only when it clarifies a specific decision.

## Packets by kind of asset

- **Character or prop (animatable specification).** Supply action poses, camera-relative silhouettes, deformation and contact needs, dimensions and scale, appearance states and likely failures. A static turnaround that cannot support performance is the typical gap. Include turnarounds only where they help, and add dynamic poses, the deformation envelope, material layers, state changes and the colour and light conditions.
- **Environment.** Maps, landmarks, circulation and camera zones, modular logic, scale figures, set-dressing density, atmosphere and continuity rules, with the story-camera views it was tested from, so layout can confirm the place can be staged in (`silhouette-hierarchy.md`, Environments).
- **Effect.** Specify the lifecycle, forces, shape grammar, edge treatment, colour and value, timing, interactions and the holdout and compositing assumptions **together**; an effect described only by its isolated appearance conflicts with the shot it lands in.
- **Graphics and type.** Binding grid and spacing rules, type roles, shortest and longest copy, format variants and the responsive recompositions, with the copy matrix showing the worst realistic string at target size and duration (`style-frames-as-temporal-hypotheses.md`, Type in the frame).

Name an owner and the current version for each packet, in the file name or a one-line note, so the version in circulation is clear.

## Normalise and verify

- Normalise names, coordinates, scales, vector and texture formats, colour spaces and versions across assets. Include a template or schema only when a downstream step actually fills or consumes it.
- Record the rights and licences of production assets where relevant, and keep reference-only material apart from assets that ship.
- **Open or render the assets in the downstream path** before calling the handoff complete, check that nothing depends on private research or build files, and state what was reviewed and what was not.

`scripts/contact_sheet.py sheet` lays out the deliverables at a stated preview scale with an index back to every file, which also shows a reviewer what is missing. `scripts/variant_board_manifest.py` hashes the proof images of a selected direction (SHA-256), checks that each exists and decodes, and flags near-identical proofs, so the exact reviewed files are identifiable.

## Prove the handoff by reproduction

Choose a **production benchmark frame** that contains the system's core challenges and make it close to final pipeline conditions: representative and difficult enough to teach the pipeline, not so exceptional that it cannot guide everyday work. Then test the rules, not the artist:

1. Reconstruct a representative scene from the rules alone, or ask two artists to reproduce a related state independently from the benchmark and the rules.
2. Compare the results and find where interpretations diverge: that is where the rules or examples are thin.
3. Refine the controls and add examples, while keeping room for expressive variation.

A look that only one person can reproduce is a black box. If two artists make different frames, the fix is in the rules and the examples.

## Print from motion work

To prepare a motion-derived image for a physical print, work from the intended print dimensions: check that the raster has enough pixels for the size and viewing distance, assign an appropriate colour profile, and soft-proof (and, when the stakes justify it, proof-print) rather than trusting the screen file. Thin lines, fine grain and dark gradients are the elements most likely to change in print.

## Tools

`scripts/contact_sheet.py sheet`, `scripts/variant_board_manifest.py`, `scripts/layer_block.py annotate` for an annotated target, `scripts/styleframe_stress.py raster` for the range and failure edge of the delivered frames.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| A handoff of mood boards with no rules | references handed on instead of relationships | write the rules, examples and counterexamples |
| Only hero frames | no range proof | add the difficult states |
| Each department reads the frame differently | binding qualities unlabelled | label, add a breakdown, run the reproduction test |
| The handoff depends on private research files | process material left in | move it out; hand over rules and examples |
| Unversioned assets | no owner or version | name an owner and a version for each packet |
| The animators cannot move the asset | static turnaround only | supply poses, deformation and contact needs |

## Completion checks

- [ ] Target frames carry labelled binding qualities and their layered build.
- [ ] Rules are relationships with ranges, examples and counterexamples; fixed, preferred, optional and unresolved are marked.
- [ ] Easy and difficult states are included, with unresolved failures visible.
- [ ] Assets open and render in the downstream path, with no private dependencies.
- [ ] Two independent reconstructions agree closely enough, or the rules were refined.
