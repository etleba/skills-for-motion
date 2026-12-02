# Micro-composition and optical craft

> **Load when:** a mark, icon, letter or compact graphic needs to look equal, centred or balanced rather than measure so; calibrating a family of marks; checking a form in both polarities, at native pixels and in motion; testing whether a small difference is visible at all.

## Contents
- Optical, not mathematical
- Working order
- Calibrate against reference members
- Compare by alternation, outlier votes and negative space
- Polarity
- Native pixels and pixel phase
- Overshoot, overhang and gaps
- Is the difference visible? A threshold test
- Motion and stop rules
- Failure signatures
- Completion checks

## Optical, not mathematical

Geometric centring is a starting point. The visual system is not a coordinate inspector: apparent balance depends on silhouette, counterspace, stroke mass, asymmetry, neighbours and the direction of visual energy, and estimates of where a shape balances are pulled by an inflated representation of its outline. Perceived size follows convex-hull properties more than box size, and a formula built on that improves alignment only modestly, so measures locate suspects and a person compares at delivered size. At icon and title-card scale a one-pixel shift, a cap-height relation, a corner radius or a join can be more visible than any upstream style choice.

State the viewing condition before correcting anything: delivered size, polarity, background, motion, camera, output and neighbouring forms. A correction without a condition is incomplete.

## Working order

1. **Condition**: sizes, density, polarity, background, motion.
2. **Scaffold**: shared bounds, keylines, baseline and mean line, stroke family, corner logic, minimum detail.
3. **Reference members**: one compact, one open, one round, one diagonal or asymmetric form.
4. **Apparent size and mass before position**: a shape that seems off-centre is often too small, not mis-centred. Correct size and weight first, then optical position.
5. **Spacing and family rhythm**, then curves and strokes (see the curves reference), then raster and motion.
6. **Family and sequence review**; remove any correction that creates a new outlier elsewhere.
7. **Document the rule** (the scaffold, the principle, the approved deviations, the test condition), not a fixed offset with no reason.

Use a system correction when many members share a failure (every stroke heavy, every corner too round), a member correction for one outlier, a state correction when a component changes at a size, theme or interaction, a shot correction for a camera or pose exception, and a render correction when the vectors are sound but sampling produces the failure.

## Calibrate against reference members

Place every member beside all references at target size; calibrating only against a square makes round and diagonal members inconsistent with each other. Corrections go to apparent area and weight first.

`python scripts/optical_balance.py family --members "circle=d:M90 50 A40 40 0 1 1 10 50 A40 40 0 1 1 90 50 Z" "square=d:M12 12 H88 V88 H12 Z" --viewbox 0,0,100,100` (quote each shape; PNG members and `--dir icons/` work too) reports for each: box, ink area, convex hull area, fill ratio of box and of hull, the ink centroid and hull centre against the box centre (percent of the box), circularity, an apparent-size proxy (the square root of the mean of the hull area and the ink area), and the scale that would bring it to the family median. It flags size outliers beyond 6 per cent (`--size-tolerance`, a log-scale value), centroid offsets beyond 4 per cent (`--offset-tolerance`) and a family that lacks filled, open, round or pointed references. Use the numbers to guide corrections, not to dictate them. The hull and fill signals are also how you judge what a hull-based bridge would fill: `shape_system_lab.py --mode hull` returns the area a hull adds to a shape, which tells you whether a concavity is shallow or deep; bridge a shallow one only where the hull's fill is wanted, and keep a deep one open when it is an essential gap (below).

## Compare by alternation, outlier votes and negative space

- **Rapid alternation**: show two forms at the same position and size, alternate them, randomise the order, and repeat across scale and polarity; a perceived jump marks a mass, baseline or centre difference. `python scripts/optical_balance.py alternate --members a.png b.png --out-dir out --scales 1,0.5,0.25 --align bbox --hz 2 --seed 3` writes an A/B strip and a flicker GIF in random order and reports the centroid and box-centre shifts, the ink-area ratio and the mismatch. Watch the GIF at delivered size. Correct what the jump shows: a size jump by scaling or overshooting the smaller-looking form, a shift by moving the form by its visual mass (the reported centroid shift is a first estimate), then alternate again until the jump is gone. With more than two forms, use the outlier grid below instead of pairing every form.
- **Family outlier test**: show every member in a random, unlabelled grid, at supported mirror or rotated states, and have several reviewers mark what feels larger, darker, softer, sharper, higher or misaligned. `optical_balance.py grid --members ... --states mirror,rot90 --out-dir out --seed 1` writes the sheet and a key; `optical_balance.py aggregate --key out/family_grid_key.json --judgements j.json` keeps only outliers that at least two raters, or three repeats, agree on (`--min-raters`, `--min-repeats`). One viewer's isolated preference is not corrected. Correct the repeatable outliers, then reassess the whole family.
- **Family sorting**: remove colour, labels and surface cues and ask viewers to group forms by the intended family. Misclassifications show weak invariants, overlapping proportions or an overdominant motif; compare family recognition and individual distinction at scene scale.
- **Distribution check**: compare the family's spread of proportions, centre of gravity, axes, symmetry and motif density (the `family` table). Add role-appropriate variation where accidental clusters make members redundant; uniform statistics are not the goal.
- **Negative space**: spacing is relational, and a vertical beside a vertical encloses space differently from a curve beside a diagonal. Fill the counters and the gaps with flat colours and compare their areas and sequence, not only the shortest distance. `optical_balance.py spaces --members ... --out-dir out` marks counters teal and the open area between neighbours orange and lists the area of each gap against the median (25 per cent tolerance, `--gap-tolerance`). A gap well above the median reads as a hole and one well below as a clot: adjust the spacing, or the shapes that face the gap, toward equal apparent area (not equal minimum distance), and rerun `spaces` until no unintended gap is outside the tolerance.
- **Essential gaps**: tell the gaps that carry identity, articulation, focus or circulation from incidental ones, and protect the essential ones through contact, pose and camera changes; do not open every gap or close every void.

## Polarity

Dark-on-light and light-on-dark forms are not equivalent: light spreads, so a reversed mark can look heavier and its counters smaller. Render both, compare apparent weight, counter openness and edge spread, and make a separate reverse form when inversion changes the read, documented as a polarity variant. `python scripts/optical_balance.py polarity --members ... --out-dir out --spread 0.008 --bias 0.08` applies a stated irradiation model (blur then threshold at 0.5 plus or minus a bias), reports the light-over-dark weight and counters that close, and writes the pairs side by side. It is a proxy; check it on the real display and background.

## Native pixels and pixel phase

Inspect native delivery pixels, not an enlarged artboard: antialiasing, hinting, raster snapping and fractional transforms change the apparent geometry. Render every supported size and density and look at stem coverage, diagonals, counters and fringing; then choose per size between simplification (open counters, drop internal detail), grid fitting, an antialiasing choice (crisp edges for rules and cells) and fixed-size snapping, by what the output actually does.

`python scripts/optical_balance.py phase --members "mark=d:..." --viewbox 0,0,100,100 --sizes 16,24,32 --phases 8 --axis x --out-dir out` rasterises vector members at the delivered sizes, reports the mean stroke width in pixels, and steps the shape across the pixel grid, reporting how much edge sharpness swings between phases. A thin feature (under about 2.5 px) with a swing above 10 per cent will shimmer as it moves, and a feature under 1 px can vanish. Move thin features through difficult phases, rotations and scales at native frame rate; tell coverage shimmer (the same edge changing thickness) from temporal-history ghosting (a trail from accumulated frames), and look at motion vectors and disocclusion where the renderer uses them. Correct width, frequency, contrast, timing, path, blur or sampling, and retest the same move. Light and dark themes can need different answers.

## Overshoot, overhang and gaps

Forms that meet a boundary differently need unequal geometry to look equal. Round and pointed shapes overshoot flat cap and baseline lines; compare round, pointed and flat forms on common reference lines at several sizes, weights and polarities, adjust extent for perceived equality, and record the approved relation, not a copied percentage, because optical size and weight change the need. In the same way allow round, pointed and punctuation shapes to overhang a nominal text margin so the margin looks straight; compare several real lines and centred arrangements instead of equalising bounding boxes.

## Is the difference visible? A threshold test

Before spending effort on a correction, ask whether people can see it. `python scripts/optical_balance.py threshold-plan --members mark.png --out-dir trials --stimulus size --levels 0.01,0.02,0.04,0.08,0.16 --reps 8 --seed 1` writes shuffled paired images in which one side differs by the stated amount (`size` scale, `offset` shift as a fraction of the canvas, or `weight`) and a key. Run it at the delivered size and viewing distance, record which side each person judged larger, offset or heavier, and fit with `optical_balance.py threshold-fit --plan trials/trials.json --responses r.json`: proportion correct per level, a Weibull fit with a guess rate of 0.5, the 75 per cent threshold and a bootstrap interval. The result is the difference detected in that stimulus, procedure and condition, not a universal tolerance. Detectability is also not preference and not consequence: a visible difference may not matter to the task, and an invisible one may still change a measured outcome. Use at least 40 trials and extend the levels if the top level is missed or the bottom one is already detected. When only one proposed correction is in question, a rapid alternation at the delivered size answers whether it shows; run the threshold test when the size of a tolerance has to be known.

## Motion and stop rules

An optical correction that is best statically can wobble when interpolated: treat apex position, apparent centre, stroke weight and negative space as curves over time, check that the correction enters and leaves smoothly and follows the pose rather than the screen, and never recentre every frame independently. Pivot on perceived structure when the geometric centre makes a mark wobble. Stop when the target-size family has no meaningful outliers, unfamiliar reviewers cannot consistently find the defect, further correction only trades conditions, the difference disappears under delivery sampling, or what remains is the intended craft. Keep deliberate irregularity that carries identity; correction should clarify, not regularise character away.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Circle looks smaller than the square | equal boxes, unequal apparent area | modest overshoot or scale; confirm by alternation |
| Icon feels off-centre | directional mass or open side | shift by visual mass; check in the random grid |
| Family looks inconsistent | box alignment only | calibrate against references; vote on outliers |
| Small icon looks muddy | internal detail, close gaps | simplify, open counters, test native size |
| Reversed logo looks heavier | irradiation | build the reverse form; check `polarity` |
| Thin line shimmers in motion | sub-pixel coverage changes | widen, snap, soften, or change speed (`phase`) |
| Correction creates drift elsewhere | local edit not tested family-wide | reduce or redistribute it |

## Completion checks

- [ ] Native-size stills and moving states were inspected, and each supported size was rendered.
- [ ] Size was corrected before position, against reference members of different mass types.
- [ ] Both polarities were compared and corrections preserve identity rather than regularise it.
- [ ] Repeatable outliers (not one person's preference) were corrected and the family rechecked.
- [ ] Pivot and anchor choices do not create apparent wobble in motion.
