# Shape Language

> **Load when:** designing or diagnosing a repeatable family of shapes, proportions, axes and construction rules; reducing a design to its dominant masses; contrasting characters, places or states; or setting how a form may deform in motion.

## Contents
- State the shape thesis
- Reduce to primary masses
- Assign dominant, supporting and counterpoint forms
- Draw the axes
- Build project-specific oppositions
- Vary one proportion at a time
- Rhythm, grammar and generated families
- Prepare for motion and deformation
- Tools
- Failure signatures
- Completion checks

## State the shape thesis

Write the family as a relationship, not a list of primitives: *this family should feel [physical or narrative relationship] through [mass, proportion and axis], while allowing variation in [parameters] and avoiding [stereotype or production failure].* A family of structures that look adapted rather than planned might use asymmetrical stacked masses, visible additions and irregular negative spaces, vary the local motifs, and avoid random clutter with no functional logic.

Treat circles, squares and triangles as no more than hypotheses. "Circles are friendly, triangles dangerous" is a cultural and contextual overgeneralisation. A shape language is a project-specific system of repeated relationships: rigid against fluid, compressed against elongated, symmetric against irregular, enclosed against open. Physical affordance and learned personality are different things, and body, disability, ethnicity and gender must not stand in for moral meaning.

## Reduce to primary masses

Reduce a design to three to five masses and strip the face, costume pattern and texture. Then ask:

- what dominates, and where is the centre of gravity?
- what is the main axis, and how do the masses overlap?
- what negative spaces remain?
- can family and role still be identified?

Compare weight, overlap, axis and identity in several views and in an action pose, because structure hidden by costume or texture is exposed there. This differs from turning a finished image into a few value groups: reduce the **construction**, then compare it with the value reduction (`value-structure-and-read-order.md`). Reduce the construction when the question is form, family or pose, the values when it is what reads first in a finished frame, and both when a finished frame fails and the cause is unclear. The reduction is a diagnostic, not the final design. Use primitives that are cheap to discard (spheres, boxes, wedges, cut paper, simple vector shapes) and limit the piece count; where drawing primitives is slower than tracing, trace the masses over the design in one flat colour instead.

`scripts/visual_development_builder.py mass-blockout --primitives "ellipse:200,150,60,80;ellipse:200,60,30,30;box:150,220,100,20" --output blockout.svg --annotate annotated.svg --png blockout.png` renders solid masses (ellipse, box, capsule, wedge) and reports each mass's share of the area, the union and overlap areas, the centre of gravity, the principal axis, symmetry and holes. It warns above six masses (merge pieces), for a single mass (no hierarchy to judge) and when one mass holds over 85 percent. The annotated copy draws the centre of gravity, axis and bounding box. The PNG goes to `scripts/silhouette_lab.py` (`silhouette-hierarchy.md`) to compare poses.

## Assign dominant, supporting and counterpoint forms

Give a family a **dominant** form language, **supporting** forms that reinforce function or rhythm, and a **scarce counterpoint** that creates focus or story tension: a rounded character with one small angular accessory that reads as protective intelligence, a rectilinear city with one circular civic landmark. The counterpoint works because it is scarce; constant repetition weakens it. Coordinate a scarce cue across posture, rig, eye shape, surface and staging so it behaves as one decision. Where the story is the meeting of two worlds, give each its own dominant language and let them meet as an opposition (below) instead of ranking one under the other; where a family is defined more by rhythm than by form (a city, a graphic system), let the rhythm rule below carry the hierarchy.

Measure the split with `scripts/shape_language_lab.py features` (shapes from JSON polygons or from silhouette images with `--masks`): area, perimeter, aspect, circularity, mean corner angle, acute-corner fraction, solidity, mirror symmetry, taper, centre of gravity and a signal of rounded, angular, lobed or mixed. Polygons are read vertex by vertex; a traced mask is smoothed and its corners counted as curvature peaks, so pixel staircase is not read as angularity. These are geometry, not personality.

## Draw the axes

Draw the dominant directional lines: the stable base axis, the movement or gesture axis, the gaze or action direction, the counterbalancing axis, and any repeated prop or environment directions. Check that the axes support the story focus and the range of poses, and redirect or subordinate any competing line that pulls attention away from the action or makes the stance look accidentally unstable. The blockout's annotated copy gives the principal axis and centre of gravity as a first check; an action pose, not the neutral pose, is where the axes must hold. For a form with no stable base (a flyer, a swimmer, a graphic element), take the movement axis as the main one and judge balance against the direction of travel rather than the ground; for a group, draw the axes of its masses as one shape.

## Build project-specific oppositions

Build the contrast between two characters, places or states from shape, space, edge, density and movement together, and keep a **common ancestry** so they still belong to one world. Test recognition from partial views: show a crop, a skyline fragment or a silhouette corner and ask which family or place it belongs to. Contrasts can be subverted where the baseline is understood and props, layout or behaviour support it (a rounded space with a deliberately chaotic interior); without that support it reads as inconsistency. When viewers cannot place a partial view, strengthen the contrast in a second channel (edge or density as well as shape) rather than exaggerating one; when a subverted contrast reads as inconsistency, add the prop, layout or behaviour that shows it is meant, or return it to the baseline.

`scripts/shape_language_lab.py classify` is a descriptor proxy for the partial-view and family-sorting tests (`cast-families-and-population-tests.md`): leave-one-out classification of each member into its labelled family, a confusion table, misclassified members and the descriptors that separate the families.

## Vary one proportion at a time

Choose one invariant and vary one proportion across a ladder of variants (five is a starting point, not a standard): the same three masses with different head-to-body ratios; the same width with different height and taper; the same limb count with different length and contact spread; the same footprint with different vertical subdivision. Compare the emotional and functional consequences without changing surface style, so the effect of the proportion is not confounded.

`scripts/visual_development_builder.py proportion-ladder --vary head_ratio --range 0.2,0.6 --steps 5 --output ladder.svg` draws the ladder of a three-mass figure (`head_ratio`, `body_width`, `height`, `taper`, `base_flare` or `base_height`) with each variant's measured height, width and aspect.

## Rhythm, grammar and generated families

- **Rhythm.** Reduce a repeated design to an ordered sequence of relative sizes and gaps (large, small, small, gap, medium, taper) and use it across windows, panels, limb segments, type or timing. Vary it by scaling, reversal or omission, not by repeating the outline. `scripts/shape_language_lab.py rhythm --values 14,4,4,-4,9,8,7,6` (positive sizes, negative gaps) or `--scan silhouette.png --axis x --line 0.5` returns the strip, relative sizes, interval ratios and variants, and warns when every element is the same size.
- **Grammar.** Generate forms hierarchically from primitives with explicit transforms, ranges, subdivision and stopping rules, and add **context** so the grammar cannot produce unusable results: nothing near a face may obscure expression; modules near the ground become supports or doors; tapers near joints leave articulation clearance; repeated motifs thin out in background tiers; negative spaces widen at action extremes; ornament does not cross a deformation zone. Preview many seeds and reject the emergent patterns that fail. `scripts/visual_development_builder.py shape-family`, `silhouette-variants` and `edge-study` write seeded families of forms, controlled variants of one polygon and one contour under hard, soft, graphic and broken edges.
- **Spacing in time.** For large graphic systems, divide the frame into groups, give each a shape operation, divide time into phrases and assign transformations by group while keeping the phrase structure.

## Prepare for motion and deformation

Choose shapes that stay legible through rotation, deformation, overlap, blur and small size, and decide where topology or rig may change without losing identity. Turn a family's shape identity into **movement behaviour** (path geometry, acceleration, compression and stretch, group synchrony, rotation axis, transition shape, stillness) and not merely rotated copies of the shape.

- **Deformation envelope.** Record the maximum bend before identity fails, the squash and stretch limits, taper change under action, joint collapse and expansion, motif distortion, and the recovery time and path to the base silhouette. The envelope must preserve the critical masses, articulation gaps and motifs; test the extremes as silhouettes and as few-value forms.
- **Permitted cheats.** List the departures that are allowed (hidden joints visible only in action, angle-specific limb repositioning, 2D redraws or shape swaps, camera-dependent thickness, a separate prop-holding appendage, simplified background variants) so animators know what may bend and what may not.
- **Limited bodies.** When a rigid or miniature body cannot move much, concentrate expression in the channels that can (eyes, small appendages, timing), simplify the competing surroundings, and test dedicated holding or contact appendages.
- **Transformation.** For a character that changes, record which mass stays recognisable, which proportions change and whether the centre of gravity rises or falls. A middle form that is only an average of two states is the usual failure.

## Tools

`scripts/visual_development_builder.py` (mass-blockout, proportion-ladder, shape-family, silhouette-variants, edge-study); `scripts/shape_language_lab.py` (features, population, rhythm, curvature, classify); `scripts/silhouette_lab.py` for poses and states; `scripts/design_drift_overlay.py alternate` for alternation tests.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| The language is "use circles" | primitive named, relationship not | write the thesis sentence and the counterpoint |
| The same primitive at every scale and role | no dominant or support hierarchy | assign roles and scarcity |
| Identity depends on a tertiary motif | masses carry nothing | rework the masses; re-run the reduction |
| The silhouette collapses when rotated or deformed | single-view design | test extremes; define the envelope |
| Monotonous repetition | no exception rule | add a counterpoint or vary the rhythm |
| A generated family is formally consistent and unusable | grammar without context rules | add the context restrictions and re-preview seeds |

## Completion checks

- [ ] The thesis is a relationship with allowed variation and an exclusion.
- [ ] The design survives reduction to three to five masses in several views and an action pose.
- [ ] Dominant, supporting and scarce counterpoint forms are named, and the axes support the action.
- [ ] Oppositions share an ancestry and were tested from partial views.
- [ ] The deformation envelope and permitted cheats are written.
