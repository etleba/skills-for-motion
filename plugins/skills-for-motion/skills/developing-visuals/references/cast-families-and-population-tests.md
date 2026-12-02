# Cast, Families and Population Tests

> **Load when:** several characters, props, places or symbols must read as one family and as different individuals; members look interchangeable; it is unclear which cue carries identity; crowds or backgrounds need tiering; or a symbol family needs optical balance.

## Contents
- Line up the cast
- Test family and individual together
- Separate what carries identity
- Tier crowds and backgrounds
- Balance a symbol family
- Alternation and blind judgements
- Tools
- Failure signatures
- Completion checks

## Line up the cast

Place every character, vehicle or building at a comparable scale in a neutral pose and review: silhouette distinction, centre-of-gravity range, height and width rhythm, head-to-body ratio, appendage spread, dominant axis, negative-space pattern, family resemblance, redundancy and role hierarchy. Then review again at the **intended scene scale**: a line-up exaggerates differences that vanish in the shot, and the shot is what the viewer sees.

Compare the population's distribution of proportions, centre of gravity, axes, symmetry and motif density. Where accidental clusters make members redundant, add role-appropriate variation; uniform statistics are not the goal, interchangeable members are the fault. Refine the intervals between assets as well as each asset, including proportion bands across the cast and the intended opposition to the environment. A cast of individually strong forms becomes monotonous when every member uses the same proportion band and refinement level.

A **controlled-variation grid** helps plan the spread: columns for one parameter at a time (width, taper, symmetry, motif count, height, limb length, negative-space openness), rows for role or rank. It exposes redundant combinations and keeps the population deliberate.

`scripts/silhouette_lab.py compare cast/*.png --labels a,b,c --sheet lineup.png --scene-height 48` extracts each silhouette, computes descriptors (aspect, extent, solidity, centre of gravity, enclosed gaps, eccentricity, symmetry and an eight-band width profile), pairwise overlap after alignment at a common height and again at `--scene-height`, descriptor distances, each member's nearest neighbour, and a labelled sheet. It warns for pairs above `--redundant-iou` (0.85 by default) and for pairs that are distinct in the line-up but overlap at scene scale. `scripts/shape_language_lab.py population` reports the spread of proportion, centre of gravity, axis, symmetry and corner count and clusters members within `--min-distance` standard deviations of each other in the same role.

## Test family and individual together

Show the designs **without colour, names or surface detail** and ask reviewers to group them by family or faction. Compare the grouping with intent, and read two scores together: family recognition (same-family forms grouped more often than different-family forms) and individual distinction (same-family forms still told apart). A family that is recognised but whose members are never told apart needs more role variation; a family that is not recognised needs stronger shared invariants. Compare equalised neutral views with the actual scene distances: either may exaggerate distinctions the other loses.

Diagnose misgrouped members:

| Misgrouping | Likely cause |
|---|---|
| A member goes with another family | invariants too weak, or proportions overlap that family |
| A member is split from its own | a local motif dominates, or the member breaks the family structure |
| Everything groups by colour or surface | surface or palette carries identity instead of structure |

Run it with `scripts/perceptual_trials.py schedule --kind blind-order --items a,b,c,... --seed 7 --output order.json --key key.json`, which gives a coded, randomised order and a separate key, and analyse the viewers' groupings with `sorting` (within-family and between-family grouping, family recognition, individual distinction, items closer to another family than their own). The outline-only proxy is `scripts/shape_language_lab.py classify`, which classifies members leave-one-out from descriptors, but only people show how a family reads. A handful of viewers is a direction, not a finding.

## Separate what carries identity

Build competing variants that deliberately pull apart four things: structural grammar (mass hierarchy, axis, proportion), primitive stereotype (round for friendly), surface motif and palette or material. Compare which variants still belong to the family when one is removed or changed, then repeat during motion, because identity that survives a still can be lost in a squash, a turn or a blur. Identity-critical relationships are the ones to hold; the rest may vary by role. Compare with explicit names and logos removed. Where competing variants are too costly to build, strip one carrier at a time from the existing designs (greyscale for palette, a flat fill for surface motif, the blockout for grammar) and rerun the sorting test on each; the carrier whose removal breaks the grouping is the one that holds identity.

## Tier crowds and backgrounds

Group background actors into a small number of readable silhouette and movement classes, and vary spacing and rhythm within them rather than only costume. Make sure similar flankers do not surround the hero continuously, which would make the hero vanish into the crowd. Balance readable grouping against excessive diversity: three classes the eye can parse beat thirty unrelated shapes. Recheck by shrinking the shot (peripheral or small view) and see whether the hero still separates.

## Balance a symbol family

For symbols or any set of shapes that must feel the same size and weight:

1. Set the shared bounds or keylines (the canvas and live area) and choose several **reference shapes** that span filled, open, round, pointed and asymmetric forms.
2. Correct **apparent size and weight first**, then optical position, checking each member against all the references at actual size and in every supported state.
3. Use bounding box, convex hull, filled area and geometric centres to find outliers: `silhouette_lab.py compare` reports aspect, extent, hull and centroid for each member. These flag candidates; they do not dictate the correction, because a spiky form needs more box than a solid one.
4. Look at the **shapes of the gaps** (counters, sidebearings, container spaces), not only the minimum distances. Equalising the narrowest gap leaves different areas of space. `silhouette_lab.py gaps --hull-overlay bays.png` draws holes and the open bays a convex hull would bridge.
5. Where scaling loses recognition, draw size-specific simplifications instead of shrinking one master.

## Alternation and blind judgements

- **Quick alternation.** Alternate two forms at one position and intended size, randomise the order, and repeat across scale and polarity. A perceived jump locates a difference in mass, baseline or centre. `scripts/design_drift_overlay.py alternate A.png B.png --sizes 64,128 --polarity both --cycles 6 --seed 3 --outdir alt/` writes GIFs with exact frame timing and randomised starting order, and `perceptual_trials.py schedule --kind alternation` gives the matching trial list and key.
- **Unlabelled family.** Randomise an unlabelled family and collect repeated judgements of size, weight, sharpness and alignment, including supported mirror and rotation states. Correct the **repeatable** outliers, not one viewer's quirk, and reassess the whole family afterwards.

## Tools

`scripts/silhouette_lab.py compare` and `gaps`; `scripts/shape_language_lab.py population` and `classify`; `scripts/perceptual_trials.py schedule`, `sorting`; `scripts/design_drift_overlay.py alternate`.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Characters confuse in the shot, not in the line-up | similar outer ratios, axes, appendage spread | change proportion, spread or centre of gravity; check at scene scale |
| The family is recognised only by colour | surface carries identity | strengthen structural invariants; test without colour |
| Members look interchangeable | statistics too uniform | add role-appropriate variation |
| Identity vanishes in motion | invariants tested on stills | repeat the test during squash, turn and blur |
| The crowd swallows the hero | similar flankers adjacent | tier, space and diversify classes |
| One symbol looks heavier | box equalised, not weight | correct apparent size and weight, then position |

## Completion checks

- [ ] A line-up was reviewed at comparable scale and at scene scale.
- [ ] Redundant members were found and given role-appropriate differences.
- [ ] Family recognition and individual distinction were both read.
- [ ] Identity carriers were separated and tested during motion.
- [ ] Crowd classes are few and the hero is never continuously flanked by look-alikes.
- [ ] Symbol sets were balanced by apparent weight, with reference shapes and gap shapes checked.
