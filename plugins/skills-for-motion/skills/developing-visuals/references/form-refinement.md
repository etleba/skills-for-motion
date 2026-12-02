# Form Refinement

> **Load when:** a chosen direction is being refined into a dimensional, deforming or finished form; a model or render must be checked against its design; curves, joins and surface transitions need diagnosing; or extreme poses and mechanisms need testing before the full asset is built.

## Contents
- Refine from large to small
- Redline a model against its design
- Planes, transitions and light
- Curves, joins and contours
- Structure, anatomy and construction
- Stress the form
- Stop at useful fidelity
- Tools
- Failure signatures
- Completion checks

## Refine from large to small

Lock proportion, mass, curvature flow, plane changes, attachment and the major negative space before surface detail. Preserve the distinctive asymmetries from exploration, and keep the refined form tied to the thesis so polish does not genericise it.

Before refining, write the **invariants**: dominant silhouette, mass ratios, centre of gravity, gesture or action line, asymmetry, plane simplification, negative-space signature, focal features and the intended level of irregularity. Review every iteration against that list. An invariant may be revised on purpose; it must not be lost by accident.

Check that the form reads in more than one view. Review orthographic and perspective views and the story cameras: do masses connect, do profiles keep identity, do the hidden views reveal accidental flattening, do proportions hold under perspective, do surface transitions continue round the form? Decide which views are authoritative and which production cheats are allowed; do not force agreement with a concept drawing that deliberately cheats perspective.

## Redline a model against its design

Overlay the evolving model or posed render on the intended design, find the meaningful changes in mass, angles, spacing, asymmetry and gesture, **draw a concrete correction**, and rebuild only what supports it. Exact tracing of one projection can destroy dimensional coherence, so compare the relationships and repeat in several views.

`scripts/design_drift_overlay.py measure DESIGN.png RENDER.png --align bbox-height --output redline.png` aligns the render to the design by silhouette (`bbox-height`, `centroid` or `none`), compares mass ratio, centre-of-gravity offset, principal axis, aspect, mirror symmetry, solidity and enclosed gaps, and compares the width of the form in twelve bands from top to bottom, reporting each band beyond `--tol-width` (8 percent by default) as wider or narrower. The three-panel redline shows the design, the aligned render and the difference (red: the render extends beyond the design, blue: the design extends beyond the render). `views "front=design_f.png|render_f.png" "side=design_s.png|render_s.png"` repeats it across views and separates differences that recur (real drift) from those in one view only (usually perspective or pose). Design and render must show a comparable pose and view, or the differences describe the pose. The loop from redline to rebuilt asset is in `revision-and-redlining.md`.

## Planes, transitions and light

- **Plane map.** Give the major planes flat colours with no material or texture and rotate the form under broad and hard grazing light. If plane boundaries look arbitrary or noisy, simplify; if the form collapses, strengthen the directional changes. Distinguish arbitrary bumps from missing structural turns.
- **Clay-light check.** Light a neutral material with broad three-quarter light, hard grazing light, top and bottom light, low-key and high-key settings and a turntable. Look for pinching, unwanted lumps, asymmetry and silhouette, then repeat with the real material, since material changes perceived form.
- **Transition map.** Classify each significant surface transition as broad and soft, compressed and soft, sharp, broken or stepped, pinched, blended or overlapping, and check the distribution against scale, anatomy, material and style. Uniform softness inflates the form into something generic; uniform sharpness makes faceted noise. Redistribute the transitions rather than adding detail.
- **Structural rhythm.** Trace the sequence of expansions, compressions, tapers and gaps along a limb, building or prop and write it as a rhythm strip (`shape-language.md`). Refine irregularities that feel accidental and protect the deliberate ones.

## Curves, joins and contours

`scripts/shape_language_lab.py curvature --input shapes.json` (or `--masks silhouette.png`) resamples a closed contour by arc length, smooths it, and reports curvature normalised so a circle of the same area is 1. It lists **flats** (runs below `--flat`, 0.15 by default, at least `--min-flat` of the outline) and says whether each feeds a bend (above `--bend`), counts convex-concave flips, and with `--comb comb.png` draws a curvature comb for one shape. Use it for:

- **Flats before a bend.** A straight-looking run that feeds a bend is usually a handle or control-point distribution problem. Redistribute handle lengths and the controlling points; do not patch locally.
- **Inflections.** Mark the convex-to-concave changes you intend, remove accidental inflections and restore missing ones, comparing related forms where a shared shape rhythm matters.
- **Joins.** Choose the intended continuity at each join: position, tangent and curvature. `--joins 12,40` (vertex indices of the input polyline) reports the tangent break in degrees and the curvature jump at each join and classes it G1 or G2; a tangent break above `--max-tangent-break` is a warning. A deliberately lower-continuity corner is a design choice and stays.
- **Bézier economy.** Identify the necessary endpoints and curve events, remove redundant controls, set tangent handles where a tangent is required and adjust only the controls that resolve the visible defect. Compare the shape and its editability, not the node count.

## Structure, anatomy and construction

- **Landmarks and articulation.** For biological forms identify skeletal landmarks, joint axes and soft-tissue transitions; for built forms identify supports, hinges, fasteners, access and load paths. Refinement should make these intelligible without over-explaining them, and use them to resolve clearances and credible assembly.
- **Anatomy compression.** Study the real structure, identify what supports pose and weight, select the features critical to recognition, exaggerate or simplify according to the concept, test from every view and in motion, and remove information that competes with the designed hierarchy. Anatomy makes exaggeration convincing; it is not for normalising every character.
- **Construction narrative.** For props and environments write how the object was made, used, maintained and altered; it guides seams, thickness, supports, wear and modular variation, and stays subordinate to the primary design.
- **Designed material failure.** Separate the outer surface, the internal structure and expelled matter; relate the break's shape, direction, mass, texture and reflectance to the object and the applied action; keep the relevant damage through the aftermath. Simplify the anatomy to what the shot needs to read, and avoid scattering undifferentiated fragments.
- **Where detail lives.** Decide which forms belong in base geometry, displacement, groom or shader. A form critical to silhouette, deformation or contact must not sit in fragile downstream detail. Topology is form support: edge loops, density and poles shape the deformed result, so review deformed forms, not wireframes.

## Stress the form

Test before the whole asset is built:

- **Pose and deformation tests:** maximum compression and extension, twist, weight-bearing and contact, articulation (face or mechanism), prop interaction, an extreme camera angle, overlap with other assets and return to neutral. Review silhouette, volume, joint collapse, surface sliding and style retention.
- **Action tests.** Put a proposed body or prop through its required contact, holding, striking and balance actions. When it fails, trace the cause to leverage, joint placement, contact spread, collision or appendage reach, then change the geometry or use an explicit view-specific construction while keeping identity.
- **One-uncertainty prototypes.** Build a temporary rig or mock-up (simple bones, a lattice, armature, wire, card hinges, proxy parts) that answers one uncertainty (a shoulder, a grip, a wing fold, a door, a replacement-face seam) before finishing the asset, then retest the integrated asset. Do not let the prototype become a premature final rig.

## Stop at useful fidelity

Detail only where it changes perception at the target scale or supports material or identity. View at the intended screen size and distance, render at close, medium and far and mark which forms survive at each (a form that vanishes is unnecessary, close-up only or in need of enlarging; do not enlarge everything), and review in blur and greyscale. Allocate effort by narrative importance, camera distance and duration, deformation risk, reuse frequency and material and light sensitivity. Keep controlled imperfection: structural asymmetry, fabrication irregularity, damage or history and medium-specific marks are part of the design; only a modelling artefact is automatically unwelcome.

## Tools

`scripts/design_drift_overlay.py measure` and `views`; `scripts/shape_language_lab.py curvature`; `scripts/value_structure.py squint` and `groups` for blur and value reviews; `scripts/styleframe_stress.py raster` for distance and size stress.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Detail added to cover weak proportion | structure unresolved | go back to masses and the invariant list |
| Everything smooth and generic | blanket smoothing | restore distinctive transitions and asymmetry |
| The model matches one view only | one projection traced | redline in several views and define authoritative views |
| Surface looks noisy or lumpy under hard light | arbitrary planes | run a plane map and simplify |
| Joint pinches or collapses | deformation ignored until lock | stress test; add support where bending happens |
| Refining features that vanish at delivery size | no target-scale test | run a distance ladder |

## Completion checks

- [ ] The invariants were written and each iteration was reviewed against them.
- [ ] The form was checked in several views, with authoritative views and permitted cheats named.
- [ ] Redlines compare relationships and are repeated across views.
- [ ] Curvature, joins and transitions were inspected, and deliberate low-continuity corners are recorded as choices.
- [ ] Extreme poses and the one uncertain mechanism were tested early.
- [ ] Refinement stopped at the fidelity the target scale shows.
