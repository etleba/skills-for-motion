# Graphic grammar and composition

> **Load when:** setting or checking the graphic rules that persist through a piece: grid, spacing, balance, empty space, scale roles, repeated modules, crops and aspect-ratio variants.

## Contents
- Grammar before motion
- Grid as a scaffold that behaves over time
- Spacing vocabulary
- Balance
- Empty space as a resource
- Scale roles
- Aspect ratios and densities
- Modules, collage and projection
- Failure signatures
- Completion checks

## Grammar before motion

A grammar is the set of relations that make later frames predictable: alignment families, scale ratios, repetition, containment, cropping, layering, the amount of empty space and the dominant shape vocabulary. Write it as rules another maker could apply to a new frame, then split the relations into those that stay still through the piece (the anchors) and those allowed to transform. A composition with no persistent anchor reads as unrelated frames.

A hero frame is not a system. Prove the grammar by making two contrasting applications from the same rules (a dense frame and a quiet one). If the second needs improvised relationships, the rules are missing something.

## Grid as a scaffold that behaves over time

1. Fix the outer frame, the action-safe and title-safe areas (3.5 and 5 per cent inset is the usual starting pair), margins, columns and gutters, a baseline unit if text is involved, the permitted spans and the break conditions.
2. Decide what the grid does in time. Fixed while content moves is the default and gives the strongest precision. The grid may move with the content, deform, be revealed by a transition, differ per state, or be broken at a story beat. State which, because a break only means something once the rule has been seen.
3. Draw the scaffold over real frames, not over the layout file: `python scripts/motion_graphics_builder.py grid --width 1280 --height 720 --margin 96 --columns 12 --gutter 24 --baseline 24 --output grid.svg` writes an overlay (green margins, orange columns, blue action-safe, red title-safe, purple baselines).
4. Measure the composition against it: `python scripts/layout_audit.py grid --scene scene.json --t 2.4 --columns 12 --margin 96 --gutter 24 --tolerance 6` lists the edge-alignment families (left, centre, right, top, middle, bottom), the margins, elements that share no edge with anything (orphans) and left edges that miss a declared column line. `--image frame.png` does the same on a rendered frame, treating each ink region as an element (`--merge 6` joins letters into words).

Read the result as a question, not a verdict. A grid that feels rigid has no spans, breaks or secondary grid; a grid that feels absent has inconsistent intervals. Round shapes and overhanging text align optically, so a few pixels off the bounding-box line may be right.

## Spacing vocabulary

Build the scale from the content and the type rhythm rather than a default: assign distinct distances to internal padding, related items, components and larger regions (four to six values is typical). Compare a linear progression (multiples of a base), a geometric one (a constant ratio) and a hybrid (linear while small, geometric after). Name the exceptions: an optical alignment or a deliberate grouping may break the scale, and an exception you can name is a decision; one you cannot is an error.

`python scripts/layout_audit.py spacing --scene scene.json --t 2.4` measures the gap to each element's nearest neighbour on each axis, clusters the values (6 per cent tolerance), reports the vocabulary, fits linear and geometric scales and lists one-off gaps. More than six distinct values or no fit within 15 per cent means the spacing is improvised. Run it again after every reflow: relations that held at one size often break at another, and animated layouts need stable grouping at every arrangement they pass through.

## Balance

Geometric centring is a starting point. Perceived weight comes from size, contrast, saturation, complexity, edge sharpness, meaning, position and motion; a small face or a word can outweigh a large quiet field.

1. Blur the frame until detail is gone and mark the centres of attraction. `python scripts/layout_audit.py balance --scene scene.json --t 2.4 --map` gives the weighted centre of the elements, a blurred weight map with its top attraction peaks, and for each element the shift in the centre if it is removed.
2. Compare the centre to the anchor you intend (`--anchor x y`; the frame centre by default). An off-centre result is fine when the tension is wanted; otherwise add a counterweight, a direction or a continuation (a cropped element whose implied continuation balances the frame). The report suggests a counterweight position and the weight it needs.
3. Remove elements one at a time. An element whose removal moves nothing and carries no meaning has no balancing role; random placement is not asymmetry.
4. Repeat at each key beat, because equilibrium changes as subjects, type and camera move.

## Empty space as a resource

Empty space can isolate a focus, give a reading rest, prepare an entry, indicate direction, hold an unseen continuation, let type sit with footage, or form an image by absence. Reserve it before it is filled and give it a job. `python scripts/layout_audit.py space --scene scene.json --times 0.3,0.8,1.5,2.4` reports the open share and the largest empty rectangles at each time; a frame with no region above about 8 per cent of the area at some time has no rest, entry or isolation there. Space that feels accidental usually has no job; space that is filled early cannot serve a later beat. Fill the frame instead when the beat needs density (an overview, a burst, a crowded world) and give the following beat the rest; read the open share at that beat's time to confirm the choice.

## Scale roles

Define three or more roles (hero, functional reading, support, detail) and keep adjacent roles at least 1.25 times apart, or the viewer sees one muddy size. Promote or demote an element by scale only when hierarchy, perspective or state changes, never as constant zooming. `python scripts/layout_audit.py scale --scene scene.json --times 0.5,1.0,2.4` clusters element sizes on a log scale, names the roles, reports the ratios between them and flags elements that change size in nearly every sample.

## Aspect ratios and densities

Recompose for each materially different aspect ratio and content density instead of cropping. Hold relations, not coordinates: reading order, which elements share an edge, relative sizes, the focal hierarchy. When space or time shrinks, drop tertiary content before the primary relationships break, re-author motion rather than clipping it, and keep type above its minimum size.

- Build crop families (tight, medium, environmental, transitional) and test whether the cropped object is still identifiable, whether the crop creates useful tension rather than an accident, and whether the motion path resolves what the crop hides. Keep off-frame continuation only where it reads as deliberate.
- Compare variants with `python scripts/layout_audit.py relations --scenes landscape.json portrait.json --t 2.4`: it lists the relations that flip (order, vertical or horizontal position, relative size) and whether the largest element changes. Coordinates that match across variants usually mean a crop, not a recomposition.
- `python scripts/frame_safe_area.py scene.json` checks animated outlines against the frame and safe area through the whole move; give an element `settled_from` so an entrance from off-frame is not reported.

## Modules, collage and projection

- **Modular sets** (corners, transition pieces, functional variants): define size, orientation, curvature and function variants that interoperate, vary their sequence and context, and keep unique structures for emphasis. Identical modules at identical timing read as machine noise.
- **Collage**: give the pieces a shared edge treatment, depth rule, scale logic, texture family, crop behaviour, colour relationships and transition method, and write down why they sit together. Unrelated media pasted together is the failure.
- **Perspective or orthographic**: choose by the depth and scale reading you want. Perspective gives size change with distance and convergence; orthographic holds size and parallels. Relate field of view, framing and subject distance, and treat moving the camera, changing focal length and changing orthographic scale as different operations.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Intermediate frames collide or form accidental shapes | composition designed only for hero frames | sample the move with `scripts/scene_render.py` and run `layout_audit.py contact` |
| Layout feels rigid | no spans, breaks or secondary grid | add a span, a deliberate break at a beat, or a second grid for another state |
| Frame feels empty rather than spacious | no tension, anchor or continuation | strengthen a focal relationship or add an off-frame cue |
| Variants look like different pieces | coordinates copied, relations lost | rebuild from relations; check with `relations` |
| Everything is an equal size | one scale role | define roles with at least 1.25 ratios |
| Spacing differs everywhere by small amounts | no vocabulary | fit a scale, snap to it, list exceptions |

## Completion checks

- [ ] Stable and changing relations are written down, with two contrasting applications of the rules.
- [ ] The grid's behaviour in time is stated and the composition was measured against it.
- [ ] The spacing vocabulary and scale roles are named, and were re-measured after the last reflow.
- [ ] Balance was checked at the key beats, and every reserved empty region has a job.
- [ ] Each aspect ratio keeps the reading order and focal hierarchy, and nothing sits outside the safe area while settled.
